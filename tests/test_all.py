#!/usr/bin/env python3
"""End-to-end checks for the DevOps task stack running on localhost."""
from __future__ import annotations

import base64
import ftplib
import io
import json
import os
import ssl
import time
import unittest
import urllib.error
import urllib.request

CTX = ssl._create_unverified_context()
NGINX_USER = os.environ.get("NGINX_USER", "devops")
NGINX_PASSWORD = os.environ.get("NGINX_PASSWORD", "devops1405")
ELASTIC_PASSWORD = os.environ.get("ELASTIC_PASSWORD", "DevOps_ES_1405")
FTP_USER = os.environ.get("FTP_USER", "ftpuser")
FTP_PASSWORD = os.environ.get("FTP_PASSWORD", "ftp1405")


def auth_header(user, pwd):
    return "Basic " + base64.b64encode(f"{user}:{pwd}".encode()).decode()


import http.client as httpclient
from urllib.parse import urlparse


def http(url, headers=None, method="GET", timeout=8):
    parsed = urlparse(url)
    hdrs = headers or {}
    if parsed.scheme == "https":
        conn = httpclient.HTTPSConnection(parsed.hostname, parsed.port or 443, timeout=timeout, context=CTX)
    else:
        conn = httpclient.HTTPConnection(parsed.hostname, parsed.port or 80, timeout=timeout)
    path = parsed.path or "/"
    if parsed.query:
        path = path + "?" + parsed.query
    try:
        conn.request(method, path, headers=hdrs)
        resp = conn.getresponse()
        body = resp.read()
        hdr_map = {k: v for k, v in resp.getheaders()}
        return resp.status, hdr_map, body
    finally:
        conn.close()


def wait_http(url, ok_codes, headers=None, tries=40, delay=3):
    last = None
    for _ in range(tries):
        try:
            code, hdrs, body = http(url, headers=headers)
            last = code
            if code in ok_codes:
                return code, hdrs, body
        except Exception as exc:  # noqa: BLE001
            last = str(exc)
        time.sleep(delay)
    raise AssertionError(f"{url} not ready, last={last}")


class NginxScenarioTests(unittest.TestCase):
    def test_local_requires_basic_auth(self):
        code, hdrs, _ = http("https://127.0.0.1:8090/local/")
        self.assertEqual(code, 401)
        self.assertIn("basic", hdrs.get("Www-Authenticate", hdrs.get("WWW-Authenticate", "")).lower())

    def test_local_static_page_with_auth(self):
        code, hdrs, body = wait_http(
            "https://127.0.0.1:8090/local/",
            {200},
            {"Authorization": auth_header(NGINX_USER, NGINX_PASSWORD)},
        )
        html = body.decode("utf-8", "replace")
        self.assertIn("رصدخانه", html)
        self.assertIn("/local", html)
        server = hdrs.get("Server", "")
        self.assertNotRegex(server, r"nginx/\d")
        self.assertEqual(hdrs.get("X-Content-Type-Options", "").lower(), "nosniff")
        self.assertTrue(hdrs.get("X-Xss-Protection", hdrs.get("X-XSS-Protection", "")).startswith("1"))
        self.assertIn("max-age", hdrs.get("Strict-Transport-Security", "").lower())

    def test_net_redirects_to_google(self):
        code, hdrs, _ = wait_http("https://127.0.0.1:8008/net", {301, 302})
        location = hdrs.get("Location", "")
        self.assertIn("google.com", location.lower())
        server = hdrs.get("Server", "")
        self.assertNotRegex(server, r"nginx/\d")
        self.assertEqual(hdrs.get("X-Content-Type-Options", "").lower(), "nosniff")

    def test_https_healthz(self):
        code, _, body = wait_http("https://127.0.0.1:8090/healthz", {200})
        self.assertIn(b"local-ok", body)
        code, _, body = http("https://127.0.0.1:8008/healthz")
        self.assertEqual(code, 200)
        self.assertIn(b"net-ok", body)


class PipelineTests(unittest.TestCase):
    def test_rsyslog_file_via_ftp(self):
        deadline = time.time() + 90
        last_err = None
        content = ""
        while time.time() < deadline:
            try:
                ftp = ftplib.FTP()
                ftp.connect("127.0.0.1", 21, timeout=8)
                ftp.login(FTP_USER, FTP_PASSWORD)
                names = ftp.nlst()
                buf = io.BytesIO()
                target = "myfirstlog.log" if "myfirstlog.log" in names else (names[0] if names else None)
                if target:
                    ftp.retrbinary(f"RETR {target}", buf.write)
                    content = buf.getvalue().decode("utf-8", "replace")
                ftp.quit()
                if "myfirsylog" in content and "tehran" in content:
                    break
            except Exception as exc:  # noqa: BLE001
                last_err = exc
            time.sleep(3)
        self.assertIn("myfirsylog", content, msg=f"ftp err={last_err} body={content[:200]}")
        self.assertIn("hello devops", content)
        self.assertIn("tehran", content)

    def test_elasticsearch_has_docs_and_ilm(self):
        headers = {"Authorization": auth_header("elastic", ELASTIC_PASSWORD)}
        wait_http("http://127.0.0.1:9200/_cluster/health", {200}, headers, tries=60, delay=4)
        code, _, body = http("http://127.0.0.1:9200/_ilm/policy/devops-logs-rollover-policy", headers)
        self.assertEqual(code, 200)
        policy = json.loads(body.decode())
        phases = policy["devops-logs-rollover-policy"]["policy"]["phases"]
        for name in ("hot", "warm", "cold", "delete"):
            self.assertIn(name, phases)
        self.assertIn("rollover", phases["hot"]["actions"])

        code, _, body = http(
            "http://127.0.0.1:9200/_alias/devops-logs-write",
            headers,
        )
        self.assertEqual(code, 200)

        aliases = json.loads(body)
        writers = [
            name for name, info in aliases.items()
            if info["aliases"]["devops-logs-write"].get(
                "is_write_index"
            ) is True
        ]
        self.assertEqual(len(writers), 1)

        code, _, body = http(
            f"http://127.0.0.1:9200/{writers[0]}/_ilm/explain",
            headers,
        )
        self.assertEqual(code, 200)

        ilm = json.loads(body)["indices"][writers[0]]
        self.assertTrue(ilm["managed"])
        self.assertEqual(
            ilm["policy"], "devops-logs-rollover-policy"
        )
        self.assertNotEqual(ilm.get("step"), "ERROR")

        deadline = time.time() + 180
        count = 0
        while time.time() < deadline:
            code, _, body = http("http://127.0.0.1:9200/devops-logs-write/_count", headers)
            if code == 200:
                count = json.loads(body.decode()).get("count", 0)
                if count >= 1:
                    break
            time.sleep(4)
        self.assertGreaterEqual(count, 1, "expected at least one log in Elasticsearch")
        code, _, body = http(
            "http://127.0.0.1:9200/devops-logs-write/_search?q=iran.city:tehran&size=1",
            headers,
        )
        self.assertEqual(code, 200)
        hits = json.loads(body.decode())["hits"]["hits"]
        self.assertTrue(hits)
        src = hits[0]["_source"]
        self.assertIn("iran", src)
        self.assertEqual(src["iran"]["city"], "tehran")
        self.assertEqual(src["iran"]["hOffset"], 2 * src["iran"]["population"])
        self.assertEqual(src["iran"]["vOffset"], 100)

    def test_kibana_and_akhq_and_ops_portal(self):
        wait_http("http://127.0.0.1:8080", {200, 301, 302, 307})
        wait_http("http://127.0.0.1:8888/healthz", {200})
        headers = {"Authorization": auth_header("elastic", ELASTIC_PASSWORD), "kbn-xsrf": "true"}
        wait_http("http://127.0.0.1:5601/api/status", {200}, headers, tries=60, delay=5)
        code, _, body = http("http://127.0.0.1:5601/api/saved_objects/_find?type=dashboard", headers)
        self.assertEqual(code, 200)
        titles = json.dumps(json.loads(body.decode()))
        self.assertIn("DevOps", titles)


if __name__ == "__main__":
    unittest.main(verbosity=2)

#!/usr/bin/env python3
"""Live verification of every DevOps-task requirement against localhost."""
from __future__ import annotations

import base64
import ftplib
import http.client as httpclient
import io
import json
import re
import ssl
import subprocess
import time
from urllib.parse import urlparse

CTX = ssl._create_unverified_context()
oks: list[str] = []
fails: list[str] = []


def ok(msg: str) -> None:
    oks.append(msg)
    print("OK  ", msg)


def fail(msg: str) -> None:
    fails.append(msg)
    print("FAIL", msg)


def http(url: str, headers=None, method="GET", timeout=10):
    parsed = urlparse(url)
    hdrs = headers or {}
    if parsed.scheme == "https":
        conn = httpclient.HTTPSConnection(
            parsed.hostname, parsed.port or 443, timeout=timeout, context=CTX
        )
    else:
        conn = httpclient.HTTPConnection(parsed.hostname, parsed.port or 80, timeout=timeout)
    path = parsed.path or "/"
    if parsed.query:
        path = path + "?" + parsed.query
    try:
        conn.request(method, path, headers=hdrs)
        resp = conn.getresponse()
        body = resp.read()
        return resp.status, {k: v for k, v in resp.getheaders()}, body
    finally:
        conn.close()


def auth(user: str, password: str) -> dict:
    token = base64.b64encode(f"{user}:{password}".encode()).decode()
    return {"Authorization": f"Basic {token}"}


def docker(*args: str) -> str:
    return subprocess.check_output(["docker", *args], text=True, encoding="utf-8", errors="replace")


def main() -> int:
    code, headers, _ = http("https://127.0.0.1:8090/local/")
    www = headers.get("WWW-Authenticate", "")
    (ok if code == 401 and "basic" in www.lower() else fail)(
        f"8090/local without auth -> {code} {www}"
    )

    code, headers, body = http("https://127.0.0.1:8090/local/", auth("devops", "devops1405"))
    html = body.decode("utf-8", "replace")
    (ok if code == 200 and "رصدخانه" in html else fail)(
        f"8090/local with auth -> {code} has_page={'رصدخانه' in html}"
    )
    server = headers.get("Server", "")
    (ok if server == "nginx" or not re.search(r"nginx/\d", server) else fail)(
        f"nginx version hidden Server={server!r}"
    )
    (ok if headers.get("X-Content-Type-Options", "").lower() == "nosniff" else fail)(
        f"nosniff={headers.get('X-Content-Type-Options')}"
    )
    xss = headers.get("X-XSS-Protection", "")
    (ok if xss.startswith("1") else fail)(f"XSS protection={xss!r}")
    hsts = headers.get("Strict-Transport-Security", "")
    (ok if "max-age" in hsts.lower() else fail)(f"HSTS={hsts}")

    code, headers, _ = http("https://127.0.0.1:8008/net")
    location = headers.get("Location", "")
    (ok if code in {301, 302} and "google.com" in location.lower() else fail)(
        f"8008/net redirect {code} Location={location}"
    )
    (ok if headers.get("X-Content-Type-Options", "").lower() == "nosniff" else fail)(
        f"8008 nosniff={headers.get('X-Content-Type-Options')}"
    )
    (ok if not re.search(r"nginx/\d", headers.get("Server", "")) else fail)(
        f"8008 Server={headers.get('Server')!r}"
    )

    code, _, body = http("https://127.0.0.1:8090/healthz")
    (ok if code == 200 and body.strip() == b"local-ok" else fail)(f"8090 healthz {code} {body!r}")
    code, _, body = http("https://127.0.0.1:8008/healthz")
    (ok if code == 200 and body.strip() == b"net-ok" else fail)(f"8008 healthz {code} {body!r}")

    code, _, _ = http("https://127.0.0.1:8090/local/", auth("devops", "wrong"))
    (ok if code == 401 else fail)(f"wrong password -> {code}")

    raw = docker("exec", "devops-rsyslog", "sh", "-c", "tail -n 5 /var/log/devops/myfirstlog.log")
    (ok if "myfirsylog :" in raw and "hello devops" in raw and "tehran" in raw else fail)(
        "rsyslog file has myfirsylog format"
    )
    line = [ln for ln in raw.strip().splitlines() if "hello devops" in ln][-1]
    match = re.search(r"hello devops (\{.*\})", line)
    if match:
        iran = json.loads(match.group(1))["iran"]
        (ok if iran["city"] == "tehran" else fail)(f"city={iran['city']}")
        (ok if iran["hOffset"] == 2 * iran["population"] else fail)(
            f"hOffset=2*population ({iran['hOffset']})"
        )
        (ok if iran["vOffset"] == 100 else fail)(f"vOffset={iran['vOffset']}")
        (ok if iran["women"] == iran["population"] // iran["women_divisor"] else fail)(
            f"women=population/divisor ({iran['women']})"
        )
        (ok if "sun1.city = (sun1.city / 100) * 90" in iran["weather"] else fail)(
            "weather formula present"
        )
        expected = round((iran["sun1_city_before"] / 100) * 90, 2)
        (ok if abs(iran["sun1_city_after"] - expected) < 0.02 else fail)(
            f"sun formula {iran['sun1_city_after']} ~ {expected}"
        )
    else:
        fail("could not parse JSON from rsyslog line")

    ftp = ftplib.FTP()
    ftp.connect("127.0.0.1", 21, timeout=10)
    welcome = ftp.getwelcome()
    ftp.login("ftpuser", "ftp1405")
    names = ftp.nlst()
    buf = io.BytesIO()
    if "myfirstlog.log" in names:
        ftp.retrbinary("RETR myfirstlog.log", buf.write)
    ftp.quit()
    content = buf.getvalue().decode("utf-8", "replace")
    (ok if "220" in welcome else fail)(f"FTP welcome={welcome[:80]!r}")
    (ok if "myfirstlog.log" in names else fail)(f"FTP names={names}")
    (ok if "myfirsylog" in content and "tehran" in content else fail)(
        f"FTP downloaded {len(content)} bytes"
    )

    desc = docker(
        "exec",
        "devops-kafka",
        "/opt/kafka/bin/kafka-topics.sh",
        "--bootstrap-server",
        "127.0.0.1:9092",
        "--describe",
        "--topic",
        "devops-logs",
    )
    (ok if "retention.ms=10800000" in desc else fail)(f"kafka 3h retention: {desc.splitlines()[0][:160]}")
    cons = subprocess.check_output(
        [
            "docker",
            "exec",
            "devops-kafka",
            "/opt/kafka/bin/kafka-console-consumer.sh",
            "--bootstrap-server",
            "127.0.0.1:9092",
            "--topic",
            "devops-logs",
            "--from-beginning",
            "--max-messages",
            "1",
            "--timeout-ms",
            "8000",
        ],
        text=True,
        encoding="utf-8",
        errors="replace",
        stderr=subprocess.STDOUT,
    )
    (ok if "hello devops" in cons or "tehran" in cons else fail)(f"kafka sample={cons[:140]!r}")

    es = auth("elastic", "DevOps_ES_1405")
    es["Content-Type"] = "application/json"
    code, _, body = http("http://127.0.0.1:9200/_cluster/health", es)
    cluster = json.loads(body)
    (ok if code == 200 and cluster.get("status") in {"green", "yellow"} else fail)(
        f"ES health {cluster.get('status')}"
    )
    code, _, body = http("http://127.0.0.1:9200/_ilm/policy/devops-logs-rollover-policy", es)
    phases = json.loads(body)["devops-logs-rollover-policy"]["policy"]["phases"]
    (ok if all(p in phases for p in ("hot", "warm", "cold", "delete")) else fail)(
        f"ILM phases={list(phases)}"
    )
    code, _, body = http("http://127.0.0.1:9200/devops-logs-write/_count", es)
    count1 = json.loads(body)["count"]
    (ok if count1 >= 1 else fail)(f"ES doc count={count1}")
    time.sleep(15)
    code, _, body = http("http://127.0.0.1:9200/devops-logs-write/_count", es)
    count2 = json.loads(body)["count"]
    (ok if count2 > count1 else fail)(f"ES still ingesting {count1} -> {count2}")
    code, _, body = http("http://127.0.0.1:9200/devops-logs-write/_search?q=iran.city:tehran&size=1", es)
    hits = json.loads(body)["hits"]["hits"]
    (ok if hits else fail)("ES has iran.city=tehran")
    if hits:
        iran = hits[0]["_source"].get("iran") or {}
        (ok if iran.get("city") == "tehran" else fail)(f"ES iran.city={iran.get('city')}")
        if iran.get("population") is not None:
            (ok if iran.get("hOffset") == 2 * iran["population"] else fail)(
                f"ES hOffset={iran.get('hOffset')}"
            )
            (ok if iran.get("vOffset") == 100 else fail)(f"ES vOffset={iran.get('vOffset')}")
    code, _, body = http("http://127.0.0.1:9200/devops-logs-*/_ilm/explain", es)
    explain = json.loads(body)
    managed = {k: v.get("phase") for k, v in explain.get("indices", {}).items() if v.get("managed")}
    (ok if managed else fail)(f"ILM managed phases={managed}")

    kb = auth("elastic", "DevOps_ES_1405")
    kb["kbn-xsrf"] = "true"
    code, _, _ = http("http://127.0.0.1:5601/api/status", kb)
    (ok if code == 200 else fail)(f"Kibana status {code}")
    code, _, body = http("http://127.0.0.1:5601/api/saved_objects/_find?type=dashboard&per_page=20", kb)
    dash = json.loads(body)
    titles = [item["attributes"]["title"] for item in dash.get("saved_objects", [])]
    ascii_titles = [t.encode("ascii", "replace").decode("ascii") for t in titles]
    (ok if dash.get("total", 0) >= 2 else fail)(
        f"Kibana dashboards ({dash.get('total')}): {ascii_titles}"
    )
    code, _, body = http(
        "http://127.0.0.1:5601/api/saved_objects/_find?type=visualization&per_page=20", kb
    )
    viz = json.loads(body)
    (ok if viz.get("total", 0) >= 5 else fail)(f"Kibana visualizations={viz.get('total')}")

    code, _, _ = http("http://127.0.0.1:8080/")
    (ok if code in {200, 301, 302, 307} else fail)(f"AKHQ {code}")
    code, _, body = http("http://127.0.0.1:8888/healthz")
    (ok if code == 200 and body.strip() == b"ok" else fail)(f"ops portal {code} {body!r}")
    code, _, body = http("http://127.0.0.1:8888/api/status")
    status = json.loads(body)
    (ok if status.get("anon_blocked") and status.get("net_redirect") else fail)(
        f"ops flags auth={status.get('anon_blocked')} redirect={status.get('net_redirect')}"
    )
    code, _, body = http("http://127.0.0.1:3000/api/health")
    (ok if code == 200 and "database" in json.loads(body) else fail)(f"Grafana {code}")
    code, _, _ = http("http://127.0.0.1:9090/-/ready")
    (ok if code == 200 else fail)(f"Prometheus {code}")

    print()
    print(f"SUMMARY  passed={len(oks)}  failed={len(fails)}")
    for item in fails:
        print("  -", item)
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())

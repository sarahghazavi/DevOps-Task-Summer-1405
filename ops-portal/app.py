#!/usr/bin/env python3
"""Ops control plane: health, pipeline stats, service directory."""
from __future__ import annotations

import base64
import json
import os
import socket
import ssl
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ELASTIC_PASSWORD = os.environ.get("ELASTIC_PASSWORD", "DevOps_ES_1405")
NGINX_USER = os.environ.get("NGINX_USER", "devops")
NGINX_PASSWORD = os.environ.get("NGINX_PASSWORD", "devops1405")
ES = os.environ.get("ELASTICSEARCH_URL", "http://elasticsearch:9200")
KIBANA = os.environ.get("KIBANA_URL", "http://kibana:5601")
AKHQ = os.environ.get("AKHQ_URL", "http://akhq:8080")
GRAFANA = os.environ.get("GRAFANA_URL", "http://grafana:3000")
PROMETHEUS = os.environ.get("PROMETHEUS_URL", "http://prometheus:9090")

CTX = ssl._create_unverified_context()


def b64(user, pwd):
    return base64.b64encode(f"{user}:{pwd}".encode()).decode()


def probe_http(url, headers=None, timeout=3):
    hdrs = headers or {}
    req = urllib.request.Request(url, headers=hdrs, method="GET")

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    opener = urllib.request.build_opener(
        NoRedirect,
        urllib.request.HTTPSHandler(context=CTX),
        urllib.request.HTTPHandler(),
    )
    try:
        with opener.open(req, timeout=timeout) as resp:
            body = resp.read(800)
            return {
                "ok": True,
                "code": resp.status,
                "server": resp.headers.get("Server", ""),
                "xss": resp.headers.get("X-XSS-Protection", ""),
                "nosniff": resp.headers.get("X-Content-Type-Options", ""),
                "snippet": body[:120].decode("utf-8", "replace"),
            }
    except urllib.error.HTTPError as exc:
        return {
            "ok": exc.code in {200, 301, 302, 307, 401},
            "code": exc.code,
            "server": exc.headers.get("Server", "") if exc.headers else "",
            "xss": exc.headers.get("X-XSS-Protection", "") if exc.headers else "",
            "nosniff": exc.headers.get("X-Content-Type-Options", "") if exc.headers else "",
            "location": exc.headers.get("Location", "") if exc.headers else "",
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}


def probe_tcp(host, port, timeout=2):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return {"ok": True}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}


def es_json(path):
    url = f"{ES}{path}"
    req = urllib.request.Request(url, headers={"Authorization": "Basic " + b64("elastic", ELASTIC_PASSWORD)})
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return json.loads(resp.read().decode())
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}


def snapshot():
    nginx_local = probe_http(
        "https://nginx:8090/local/",
        {"Authorization": "Basic " + b64(NGINX_USER, NGINX_PASSWORD)},
    )
    nginx_anon = probe_http("https://nginx:8090/local/")
    nginx_net = probe_http("https://nginx:8008/net")
    health = {
        "nginx_local_auth": nginx_local,
        "nginx_local_anon": nginx_anon,
        "nginx_net_redirect": nginx_net,
        "nginx_healthz": probe_http("https://nginx:8090/healthz"),
        "rsyslog": probe_tcp("rsyslog", 5140),
        "kafka": probe_tcp("kafka", 9092),
        "ftp": probe_tcp("ftp", 21),
        "elasticsearch": probe_http("http://elasticsearch:9200", {"Authorization": "Basic " + b64("elastic", ELASTIC_PASSWORD)}),
        "kibana": probe_http(f"{KIBANA}/api/status", {"Authorization": "Basic " + b64("elastic", ELASTIC_PASSWORD)}),
        "akhq": probe_http(AKHQ),
        "grafana": probe_http(f"{GRAFANA}/api/health"),
        "prometheus": probe_http(f"{PROMETHEUS}/-/ready"),
    }
    ilm = es_json("/_ilm/policy/devops-logs-policy")
    count = es_json("/devops-logs-*/_count")
    aggs = es_json(
        "/devops-logs-*/_search?size=0"
    )
    # extra stats
    stats = es_json(
        "/devops-logs-*/_search",
    )
    search = None
    try:
        payload = json.dumps(
            {
                "size": 0,
                "aggs": {
                    "avg_pop": {"avg": {"field": "iran.population"}},
                    "avg_sun": {"avg": {"field": "iran.sun1_city_after"}},
                    "cities": {"terms": {"field": "iran.city", "size": 5}},
                },
            }
        ).encode()
        req = urllib.request.Request(
            f"{ES}/devops-logs-*/_search",
            data=payload,
            method="POST",
            headers={
                "Authorization": "Basic " + b64("elastic", ELASTIC_PASSWORD),
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            search = json.loads(resp.read().decode())
    except Exception as exc:  # noqa: BLE001
        search = {"error": str(exc)}
    return {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "health": health,
        "ilm_exists": "devops-logs-policy" in json.dumps(ilm),
        "doc_count": count.get("count"),
        "aggs": search.get("aggregations") if isinstance(search, dict) else None,
        "nginx_version_hidden": "nginx/" not in (nginx_local.get("server") or "") and (nginx_local.get("server") in {"", "nginx", None}),
        "xss": nginx_local.get("xss") or nginx_anon.get("xss"),
        "nosniff": nginx_local.get("nosniff") or nginx_anon.get("nosniff"),
        "anon_blocked": nginx_anon.get("code") == 401,
        "net_redirect": nginx_net.get("code") in {301, 302, 307},
    }


HTML = r"""<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8"/>
<title>DevOps Ops Portal</title>
<style>
body{font-family:Tahoma,sans-serif;background:#07111f;color:#e8f1ff;margin:0}
main{max-width:1100px;margin:0 auto;padding:28px}
.card{background:#0c1c33;border:1px solid rgba(94,234,212,.25);border-radius:16px;padding:16px;margin:12px 0}
.ok{color:#34d399}.bad{color:#fb7185}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px}
a{color:#5eead4}
code{direction:ltr;display:inline-block}
.flow{direction:ltr;text-align:left;line-height:1.8}
</style>
</head>
<body>
<main>
  <h1>پورتال عملیات تسک دواپس</h1>
  <p>وضعیت زنده سرویس‌ها، امنیت Nginx و گردش داده. تازه‌سازی هر ۸ ثانیه.</p>
  <div class="card flow">
    Bash Script → TCP 5140 → Rsyslog → File + Kafka(3h retention)<br/>
    File ← FTP &nbsp;&nbsp; Kafka → AKHQ &amp; Logstash → Elasticsearch (ILM) → Kibana
  </div>
  <div class="grid" id="cards"></div>
  <div class="card">
    <h3>لینک‌ها</h3>
    <p><a href="https://localhost:8090/local/" target="_blank">Nginx /local</a> ·
       <a href="https://localhost:8008/net" target="_blank">Nginx /net</a> ·
       <a href="http://localhost:5601" target="_blank">Kibana</a> ·
       <a href="http://localhost:8080" target="_blank">AKHQ</a> ·
       <a href="http://localhost:3000" target="_blank">Grafana</a> ·
       <a href="http://localhost:9090" target="_blank">Prometheus</a></p>
    <p>FTP: <code>ftp://ftpuser@localhost</code> — مسیر فایل‌های rsyslog</p>
  </div>
  <pre id="raw" class="card" style="direction:ltr;text-align:left;overflow:auto"></pre>
</main>
<script>
async function refresh(){
  const s = await fetch('/api/status').then(r=>r.json());
  const h = s.health || {};
  const items = Object.entries(h).map(([k,v])=>{
    const ok = v && (v.ok===true || v.code===200 || v.code===302 || v.code===401);
    return `<div class="card"><b>${k}</b><div class="${ok?'ok':'bad'}">${ok?'UP':'DOWN'} ${v.code||v.error||''}</div></div>`;
  }).join('');
  document.getElementById('cards').innerHTML = items + `
    <div class="card">docs <div>${s.doc_count ?? '—'}</div></div>
    <div class="card">ILM <div class="${s.ilm_exists?'ok':'bad'}">${s.ilm_exists?'configured':'missing'}</div></div>
    <div class="card">anon /local <div class="${s.anon_blocked?'ok':'bad'}">${s.anon_blocked?'401 Basic Auth':'FAIL'}</div></div>
    <div class="card">/net redirect <div class="${s.net_redirect?'ok':'bad'}">${s.net_redirect?'302 Google':'FAIL'}</div></div>
    <div class="card">XSS <div>${s.xss||'—'}</div></div>
    <div class="card">nosniff <div>${s.nosniff||'—'}</div></div>`;
  document.getElementById('raw').textContent = JSON.stringify(s.aggs||{}, null, 2);
}
refresh(); setInterval(refresh, 8000);
</script>
</body></html>
"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print("[ops]", args[0] if args else fmt)

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-XSS-Protection", "1; mode=block")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in {"/", "/index.html"}:
            self._send(200, HTML, "text/html; charset=utf-8")
            return
        if self.path == "/api/status":
            self._send(200, json.dumps(snapshot()))
            return
        if self.path == "/healthz":
            self._send(200, "ok\n", "text/plain; charset=utf-8")
            return
        self._send(404, json.dumps({"error": "not found"}))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8888"))
    print(f"[ops] listening on {port}")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()

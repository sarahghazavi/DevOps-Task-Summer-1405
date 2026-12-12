#!/usr/bin/env python3
"""Ensure the shared lab administrator exists in Elasticsearch."""

import base64
import json
import urllib.request
import urllib.error
from pathlib import Path

store = Path.home() / "projects/lab-config/k8s-credentials.json"

if store.stat().st_mode & 0o077:
    raise SystemExit("Unsafe credential store permissions")

credentials = json.loads(store.read_text())

elastic_password = credentials["elk-secret"]["ELASTIC_PASSWORD"]
shared_password = credentials["nginx-secret"]["NGINX_PASSWORD"]

base = "http://127.0.0.1:19200"

opener = urllib.request.build_opener(
    urllib.request.ProxyHandler({})
)

def api(path, user, password, method="GET", data=None):
    token = base64.b64encode(
        f"{user}:{password}".encode()
    ).decode()

    request = urllib.request.Request(
        base + path,
        data=json.dumps(data).encode() if data is not None else None,
        headers={
            "Authorization": f"Basic {token}",
            "Content-Type": "application/json"
        },
        method=method
    )

    with opener.open(request, timeout=15) as response:
        return json.load(response)

identity = api(
    "/_security/_authenticate",
    "elastic",
    elastic_password
)

assert "superuser" in identity["roles"]

try:
    users = api(
        "/_security/user/admin",
        "elastic",
        elastic_password
    )
except urllib.error.HTTPError as e:
    if e.code != 404:
        raise
    users = {}

if "admin" not in users:
    result = api(
        "/_security/user/admin",
        "elastic",
        elastic_password,
        "PUT",
        {
            "password": shared_password,
            "roles": ["superuser"],
            "full_name": "DevOps Lab Administrator",
            "enabled": True
        }
    )

    assert result.get("created") is True
    print("PASS: Lab administrator created")
else:
    print("PASS: Existing administrator preserved")

identity = api(
    "/_security/_authenticate",
    "admin",
    shared_password
)

assert identity["username"] == "admin"
assert "superuser" in identity["roles"]

print("PASS: Lab administrator authentication verified")

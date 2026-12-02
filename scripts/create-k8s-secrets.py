#!/usr/bin/env python3

from pathlib import Path
import base64
import json
import os
import secrets
import subprocess

ROOT = Path(__file__).resolve().parents[1]

STORE = (
    Path.home()
    / "projects/lab-config/k8s-credentials.json"
)

os.umask(0o077)

if STORE.exists():
    if STORE.stat().st_mode & 0o077:
        raise SystemExit("Unsafe credential file permissions")

    credentials = json.loads(STORE.read_text())

else:
    env = {}

    for line in (ROOT / ".env").read_text().splitlines():
        if line.strip() and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            env[key] = value

    reader_hash = env["AKHQ_READER_PASSWORD_SHA256"]

    if len(reader_hash) != 64:
        raise SystemExit("Invalid AKHQ password hash")

    akhq_config = f"""micronaut:
  server:
    port: 8080
  security:
    enabled: true
akhq:
  connections:
    devops-kafka:
      properties:
        bootstrap.servers: "kafka:9092"
  security:
    default-group: no-roles
    basic-auth:
      - username: devops-reader
        password: "{reader_hash}"
        groups:
          - reader
"""

    credentials = {
        "nginx-secret": {
            "NGINX_PASSWORD": secrets.token_hex(16),
        },
        "ftp-secret": {
            "FTP_PASSWORD": secrets.token_hex(16),
        },
        "elk-secret": {
            "ELASTIC_PASSWORD": secrets.token_hex(24),
            "KIBANA_SYSTEM_PASSWORD": secrets.token_hex(24),
            "LOGSTASH_PASSWORD": secrets.token_hex(24),
        },
        "kibana-secret": {
            "XPACK_SECURITY_ENCRYPTIONKEY":
                secrets.token_hex(32),
            "XPACK_ENCRYPTEDSAVEDOBJECTS_ENCRYPTIONKEY":
                secrets.token_hex(32),
            "XPACK_REPORTING_ENCRYPTIONKEY":
                secrets.token_hex(32),
        },
        "akhq-secret": {
            "AKHQ_CONFIGURATION": akhq_config,
            "MICRONAUT_SECURITY_TOKEN_JWT_SIGNATURES_SECRET_GENERATOR_SECRET":
                secrets.token_hex(32),
        },
    }

    STORE.parent.mkdir(parents=True, exist_ok=True)

    with STORE.open("x") as f:
        json.dump(credentials, f, indent=2)

    STORE.chmod(0o600)

    print("New Kubernetes credentials generated")

for name, values in credentials.items():
    manifest = {
        "apiVersion": "v1",
        "kind": "Secret",
        "metadata": {
            "name": name,
            "namespace": "devops",
        },
        "type": "Opaque",
        "data": {
            key: base64.b64encode(value.encode()).decode()
            for key, value in values.items()
        },
    }

    subprocess.run(
        [
            "kubectl", "apply",
            "--server-side",
            "--field-manager=devops-local-secrets",
            "-f", "-"
        ],
        input=json.dumps(manifest),
        text=True,
        check=True,
    )

print("All Kubernetes secrets configured")
print("Local credential file:", STORE)

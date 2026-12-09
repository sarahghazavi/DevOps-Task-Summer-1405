import base64
import json
import re
import secrets
import select
import subprocess
import urllib.request
import urllib.error

def kubectl(*args):
    return subprocess.check_output(
        ["kubectl", *args], text=True
    )

admin_password = base64.b64decode(
    json.loads(kubectl(
        "-n", "devops", "get", "secret",
        "elk-secret", "-o", "json"
    ))["data"]["ELASTIC_PASSWORD"]
).decode()

username = "prometheus_monitor"
role = "prometheus_monitoring"
secret_name = "elasticsearch-exporter-auth"

pf = subprocess.Popen(
    [
        "kubectl", "-n", "devops", "port-forward",
        "--address=127.0.0.1",
        "svc/elasticsearch", ":9200"
    ],
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True
)

try:
    if not select.select([pf.stdout], [], [], 20)[0]:
        raise SystemExit("ERROR: Port forward timeout")

    line = pf.stdout.readline()
    match = re.search(r"127\.0\.0\.1:(\d+) ->", line)

    if not match:
        raise SystemExit("ERROR: Port forward failed")

    base_url = f"http://127.0.0.1:{match.group(1)}"

    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({})
    )

    def request(path, method="GET", data=None,
                user="elastic", password=admin_password):

        auth = base64.b64encode(
            f"{user}:{password}".encode()
        ).decode()

        req = urllib.request.Request(
            base_url + path,
            data=json.dumps(data).encode()
                 if data is not None else None,
            method=method,
            headers={
                "Authorization": "Basic " + auth,
                "Content-Type": "application/json"
            }
        )

        with opener.open(req, timeout=20) as response:
            return json.load(response)

    request("/_security/_authenticate")
    print("PASS: Elasticsearch admin authentication")

    existing = kubectl(
        "-n", "monitoring", "get", "secret",
        secret_name, "--ignore-not-found", "-o", "json"
    )

    if existing.strip():
        password = base64.b64decode(
            json.loads(existing)["data"]["ES_PASSWORD"]
        ).decode()
        print("PASS: Existing credentials preserved")
    else:
        try:
            users = request(f"/_security/user/{username}")
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            users = {}

        if username in users:
            raise SystemExit(
                "ERROR: Monitoring user exists but Secret is missing"
            )

        password = secrets.token_urlsafe(32)

        secret = {
            "apiVersion": "v1",
            "kind": "Secret",
            "metadata": {
                "name": secret_name,
                "namespace": "monitoring"
            },
            "type": "Opaque",
            "stringData": {
                "ES_USERNAME": username,
                "ES_PASSWORD": password
            }
        }

        subprocess.run(
            ["kubectl", "create", "-f", "-"],
            input=json.dumps(secret),
            text=True,
            check=True
        )

    request(
        f"/_security/role/{role}",
        "PUT",
        {
            "cluster": ["monitor"],
            "indices": [{
                "names": ["*"],
                "privileges": ["monitor"],
                "allow_restricted_indices": False
            }]
        }
    )

    print("PASS: Monitoring role configured")

    request(
        f"/_security/user/{username}",
        "PUT",
        {
            "password": password,
            "roles": [role],
            "enabled": True
        }
    )

    print("PASS: Monitoring user configured")

    for endpoint in [
        "/_cluster/health",
        "/_nodes/stats",
        "/_stats"
    ]:
        result = request(
            endpoint,
            user=username,
            password=password
        )

        print(f"PASS: Authorized access to {endpoint}")

        if endpoint == "/_cluster/health":
            print("Cluster health:", result["status"])
            print("Number of nodes:", result["number_of_nodes"])

finally:
    pf.terminate()
    try:
        pf.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pf.kill()
        pf.wait()

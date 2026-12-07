#!/usr/bin/env python3
"""Bootstrap Elasticsearch security, ILM, templates and Kibana dashboards."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

ES = os.environ.get("ELASTICSEARCH_URL", "http://elasticsearch:9200")
KIBANA = os.environ.get("KIBANA_URL", "http://kibana:5601")
ELASTIC_PASSWORD = os.environ["ELASTIC_PASSWORD"]
KIBANA_SYSTEM_PASSWORD = os.environ["KIBANA_SYSTEM_PASSWORD"]
LOGSTASH_USER = os.environ.get("LOGSTASH_USER", "logstash_internal")
LOGSTASH_PASSWORD = os.environ["LOGSTASH_PASSWORD"]


def req(url: str, method: "str" = "GET", data=None, auth=None, headers=None, timeout=30):
    body = None if data is None else json.dumps(data).encode("utf-8")
    hdrs = {"Content-Type": "application/json", "kbn-xsrf": "true"}
    if headers:
        hdrs.update(headers)
    if auth:
        user, pwd = auth
        token = (user + ":" + pwd).encode("utf-8")
        import base64

        hdrs["Authorization"] = "Basic " + base64.b64encode(token).decode("ascii")
    request = urllib.request.Request(url, data=body, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            raw = resp.read()
            return resp.status, json.loads(raw.decode() or "{}") if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            parsed = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            parsed = {"raw": raw}
        return exc.code, parsed


def wait_es():
    print("[setup] waiting for Elasticsearch")
    for _ in range(90):
        try:
            code, body = req(f"{ES}/_cluster/health", auth=("elastic", ELASTIC_PASSWORD))
            if code == 200 and body.get("status") in {"green", "yellow"}:
                print("[setup] elasticsearch", body.get("status"))
                return
        except Exception as exc:  # noqa: BLE001
            print("[setup] es not ready:", exc)
        time.sleep(4)
    raise SystemExit("Elasticsearch did not become ready")


def wait_kibana():
    print("[setup] waiting for Kibana")
    for _ in range(90):
        try:
            code, _ = req(f"{KIBANA}/api/status", auth=("elastic", ELASTIC_PASSWORD), timeout=10)
            if code in {200, 401}:
                # 200 once kibana_system is accepted; elastic user also works for status
                code2, body = req(f"{KIBANA}/api/status", auth=("elastic", ELASTIC_PASSWORD), timeout=10)
                status = (body.get("status") or {}).get("overall", {}).get("level") or body.get("level")
                if code2 == 200 and status in {"available", "green", None}:
                    print("[setup] kibana ready", status)
                    return
                if code2 == 200:
                    print("[setup] kibana status", status)
                    return
        except Exception as exc:  # noqa: BLE001
            print("[setup] kibana not ready:", exc)
        time.sleep(4)
    raise SystemExit("Kibana did not become ready")


def put(path, payload, auth=("elastic", ELASTIC_PASSWORD)):
    code, body = req(f"{ES}{path}", method="PUT", data=payload, auth=auth)
    print(f"[setup] PUT {path} -> {code}")
    if code >= 300:
        print(body)
    return code, body


def post(path, payload, auth=("elastic", ELASTIC_PASSWORD)):
    code, body = req(f"{ES}{path}", method="POST", data=payload, auth=auth)
    print(f"[setup] POST {path} -> {code}")
    if code >= 300:
        print(body)
    return code, body


def configure_users():
    post(
        "/_security/user/kibana_system/_password",
        {"password": KIBANA_SYSTEM_PASSWORD},
    )
    put(
        "/_security/role/logstash_writer",
        {
            "cluster": ["monitor", "manage_index_templates", "manage_ilm"],
            "indices": [
                {
                    "names": ["devops-logs*", "logs-devops*"],
                    "privileges": [
                        "create_doc",
                        "create",
                        "index",
                        "write",
                        "create_index",
                        "manage",
                        "auto_configure",
                        "view_index_metadata",
                    ],
                }
            ],
        },
    )
    put(
        f"/_security/user/{LOGSTASH_USER}",
        {
            "password": LOGSTASH_PASSWORD,
            "roles": ["logstash_writer", "logstash_admin"],
            "full_name": "Logstash writer for devops pipeline",
        },
    )


ILM_POLICY = {
    "policy": {
        "_meta": {
            "description": "Manual ILM for myfirsylog: hot -> warm -> cold -> delete",
            "managed": False,
        },
        "phases": {
            "hot": {
                "min_age": "0ms",
                "actions": {
                    "set_priority": {"priority": 100},
                },
            },
            "warm": {
                "min_age": "1h",
                "actions": {
                    "set_priority": {"priority": 50},
                    "readonly": {},
                    "allocate": {"number_of_replicas": 0},
                },
            },
            "cold": {
                "min_age": "3h",
                "actions": {"set_priority": {"priority": 0}},
            },
            "delete": {
                "min_age": "12h",
                "actions": {"delete": {}},
            },
        },
    }
}


INDEX_TEMPLATE = {
    "index_patterns": ["devops-logs-*"],
    "priority": 500,
    "template": {
        "settings": {
            "number_of_shards": 1,
            "number_of_replicas": 0,
            "index.lifecycle.name": "devops-logs-rollover-policy",
            "index.lifecycle.rollover_alias": "devops-logs-write",
        },
        "mappings": {
            "properties": {
                "@timestamp": {"type": "date"},
                "event_timestamp": {"type": "date"},
                "message": {"type": "text"},
                "json_payload": {"type": "text"},
                "log": {"properties": {"tag": {"type": "keyword"}}},
                "pipeline": {"properties": {"name": {"type": "keyword"}}},
                "iran": {
                    "properties": {
                        "city": {"type": "keyword"},
                        "population": {"type": "long"},
                        "men": {"type": "long"},
                        "women": {"type": "long"},
                        "hOffset": {"type": "long"},
                        "vOffset": {"type": "integer"},
                        "weather": {
                            "type": "text",
                            "fields": {"keyword": {"type": "keyword", "ignore_above": 256}},
                        },
                        "sun1_city_before": {"type": "float"},
                        "sun1_city_after": {"type": "float"},
                        "women_divisor": {"type": "integer"},
                    }
                },
            }
        },
        "aliases": {"devops-logs-read": {}},
    },
}


def require_success(result):
    code, body = result
    if not 200 <= code < 300:
        raise RuntimeError(f"Elasticsearch setup failed: {code} {body}")
    return body


def configure_ilm():
    require_success(put("/_ilm/policy/devops-logs-policy", ILM_POLICY))

    require_success(put(
        "/_ilm/policy/devops-logs-rollover-policy",
        {
            "policy": {
                "_meta": {
                    "description": "Manual rollover ILM for DevOps logs"
                },
                "phases": {
                    "hot": {
                        "actions": {
                            "rollover": {
                                "max_age": "1h",
                                "max_primary_shard_size": "512mb"
                            },
                            "set_priority": {"priority": 100}
                        }
                    },
                    "warm": {
                        "min_age": "1h",
                        "actions": {
                            "readonly": {},
                            "set_priority": {"priority": 50}
                        }
                    },
                    "cold": {
                        "min_age": "3h",
                        "actions": {
                            "set_priority": {"priority": 0}
                        }
                    },
                    "delete": {
                        "min_age": "12h",
                        "actions": {"delete": {}}
                    }
                }
            }
        }
    ))

    require_success(put(
        "/_index_template/devops-logs-template",
        INDEX_TEMPLATE
    ))

    alias = "devops-logs-write"

    code, body = req(
        f"{ES}/_alias/{alias}",
        auth=("elastic", ELASTIC_PASSWORD)
    )

    if code == 404:
        require_success(put(
            "/devops-logs-000001",
            {
                "aliases": {
                    alias: {"is_write_index": True}
                }
            }
        ))
        print("[setup] initial rollover index created")

    elif code == 200:
        writers = [
            name for name, info in body.items()
            if info.get("aliases", {}).get(alias, {}).get("is_write_index")
            is True
        ]
        if len(writers) != 1:
            raise RuntimeError(f"Invalid write alias: {writers}")
        print("[setup] existing write index:", writers[0])

    else:
        raise RuntimeError(f"Alias check failed: {code} {body}")



def kibana_req(path, method="GET", data=None):
    return req(
        f"{KIBANA}{path}",
        method=method,
        data=data,
        auth=("elastic", ELASTIC_PASSWORD),
        headers={"kbn-xsrf": "true", "elastic-api-version": "2023-10-31"},
    )


def vis_state(title, vis_type, aggs):
    return json.dumps({"title": title, "type": vis_type, "params": {}, "aggs": aggs})


def create_visualization(vid, title, vis_type, aggs, data_view_id):
    payload = {
        "attributes": {
            "title": title,
            "visState": vis_state(title, vis_type, aggs),
            "uiStateJSON": "{}",
            "description": "DevOps task sample visualization",
            "version": 1,
            "kibanaSavedObjectMeta": {
                "searchSourceJSON": json.dumps(
                    {"index": data_view_id, "query": {"query": "", "language": "kuery"}, "filter": []}
                )
            },
        },
        "references": [{"name": "kibanaSavedObjectMeta.searchSourceJSON.index", "type": "index-pattern", "id": data_view_id}],
    }
    code, body = kibana_req(f"/api/saved_objects/visualization/{vid}", method="POST", data=payload)
    if code in {409, 400}:
        code, body = kibana_req(f"/api/saved_objects/visualization/{vid}", method="PUT", data=payload)
    print(f"[setup] visualization {vid} -> {code}")
    return code


def configure_kibana():
    data_view = {
        "data_view": {
            "id": "devops-logs",
            "name": "DevOps Logs",
            "title": "devops-logs*",
            "timeFieldName": "@timestamp",
            "allowNoIndex": True,
        }
    }
    code, body = kibana_req("/api/data_views/data_view", method="POST", data=data_view)
    print("[setup] data view", code, body if code >= 300 else "ok")
    dv = "devops-logs"

    create_visualization(
        "devops-log-count",
        "myfirsylog Log Count",
        "metric",
        [{"id": "1", "enabled": True, "type": "count", "params": {}, "schema": "metric"}],
        dv,
    )
    create_visualization(
        "devops-city-pie",
        "City Distribution",
        "pie",
        [
            {"id": "1", "enabled": True, "type": "count", "params": {}, "schema": "metric"},
            {
                "id": "2",
                "enabled": True,
                "type": "terms",
                "params": {"field": "iran.city", "size": 5, "order": "desc", "orderBy": "1"},
                "schema": "segment",
            },
        ],
        dv,
    )
    create_visualization(
        "devops-pop-hist",
        "Tehran Population Histogram",
        "histogram",
        [
            {"id": "1", "enabled": True, "type": "count", "params": {}, "schema": "metric"},
            {
                "id": "2",
                "enabled": True,
                "type": "histogram",
                "params": {"field": "iran.population", "interval": 1000000},
                "schema": "segment",
            },
        ],
        dv,
    )
    create_visualization(
        "devops-sun-avg",
        "Average Sun Index (sun1.city)",
        "metric",
        [
            {
                "id": "1",
                "enabled": True,
                "type": "avg",
                "params": {"field": "iran.sun1_city_after"},
                "schema": "metric",
            }
        ],
        dv,
    )
    create_visualization(
        "devops-rate",
        "Log Rate Over Time",
        "line",
        [
            {"id": "1", "enabled": True, "type": "count", "params": {}, "schema": "metric"},
            {
                "id": "2",
                "enabled": True,
                "type": "date_histogram",
                "params": {"field": "@timestamp", "interval": "auto"},
                "schema": "segment",
            },
        ],
        dv,
    )

    panels = []
    vis_ids = [
        ("devops-log-count", 0, 0, 12, 8),
        ("devops-sun-avg", 12, 0, 12, 8),
        ("devops-city-pie", 0, 8, 12, 12),
        ("devops-pop-hist", 12, 8, 12, 12),
        ("devops-rate", 0, 20, 24, 12),
    ]
    for i, (vid, x, y, w, h) in enumerate(vis_ids):
        panels.append(
            {
                "version": "8.15.3",
                "gridData": {"x": x, "y": y, "w": w, "h": h, "i": str(i)},
                "panelIndex": str(i),
                "embeddableConfig": {},
                "panelRefName": f"panel_{i}",
            }
        )
    references = [
        {"name": f"panel_{i}", "type": "visualization", "id": vid}
        for i, (vid, *_rest) in enumerate(vis_ids)
    ]
    dash = {
        "attributes": {
            "title": "DevOps myfirsylog — Dashboard 1",
            "hits": 0,
            "description": "Sample Kibana dashboard for the data-flow scenario",
            "panelsJSON": json.dumps(panels),
            "optionsJSON": json.dumps({"useMargins": True, "syncColors": False, "hidePanelTitles": False}),
            "version": 1,
            "timeRestore": True,
            "timeTo": "now",
            "timeFrom": "now-1h",
            "refreshInterval": {"pause": False, "value": 10000},
            "kibanaSavedObjectMeta": {"searchSourceJSON": json.dumps({"query": {"query": "", "language": "kuery"}, "filter": []})},
        },
        "references": references,
    }
    code, body = kibana_req("/api/saved_objects/dashboard/devops-dashboard-1", method="POST", data=dash)
    if code >= 400:
        code, body = kibana_req("/api/saved_objects/dashboard/devops-dashboard-1", method="PUT", data=dash)
    print("[setup] dashboard 1", code)

    dash2 = {
        "attributes": {
            "title": "DevOps Tehran Demographics — Dashboard 2",
            "hits": 0,
            "description": "Population / men / women / hOffset sample dashboard",
            "panelsJSON": json.dumps(
                [
                    {
                        "version": "8.15.3",
                        "gridData": {"x": 0, "y": 0, "w": 24, "h": 12, "i": "0"},
                        "panelIndex": "0",
                        "embeddableConfig": {},
                        "panelRefName": "panel_0",
                    },
                    {
                        "version": "8.15.3",
                        "gridData": {"x": 0, "y": 12, "w": 24, "h": 12, "i": "1"},
                        "panelIndex": "1",
                        "embeddableConfig": {},
                        "panelRefName": "panel_1",
                    },
                ]
            ),
            "optionsJSON": json.dumps({"useMargins": True}),
            "version": 1,
            "timeRestore": True,
            "timeTo": "now",
            "timeFrom": "now-3h",
            "kibanaSavedObjectMeta": {"searchSourceJSON": json.dumps({"query": {"query": "iran.city : tehran", "language": "kuery"}, "filter": []})},
        },
        "references": [
            {"name": "panel_0", "type": "visualization", "id": "devops-pop-hist"},
            {"name": "panel_1", "type": "visualization", "id": "devops-rate"},
        ],
    }
    code, body = kibana_req("/api/saved_objects/dashboard/devops-dashboard-2", method="POST", data=dash2)
    if code >= 400:
        code, body = kibana_req("/api/saved_objects/dashboard/devops-dashboard-2", method="PUT", data=dash2)
    print("[setup] dashboard 2", code)


def main():
    phase = os.environ.get("SETUP_PHASE", "all")
    if phase in {"es", "all"}:
        wait_es()
        configure_users()
        configure_ilm()
        print("[setup] elasticsearch phase done")
        if phase == "es":
            return
    if phase in {"kibana", "all"}:
        wait_kibana()
        configure_kibana()
        print("[setup] kibana phase done")


if __name__ == "__main__":
    main()

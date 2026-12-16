#!/usr/bin/env python3
"""Smoke-test the Zabbix API, Grafana health endpoint and provisioned datasource."""
from __future__ import annotations

import base64
import json
import os
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ZABBIX_API_URL = os.getenv("ZABBIX_API_URL", "http://localhost:8080/api_jsonrpc.php")
GRAFANA_URL = os.getenv("GRAFANA_URL", "http://localhost:3000")
GRAFANA_USER = os.getenv("GRAFANA_ADMIN_USER", "admin")
GRAFANA_PASSWORD = os.getenv("GRAFANA_ADMIN_PASSWORD", "admin")


def request_json(url: str, payload: dict | None = None, auth: tuple[str, str] | None = None) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"}
    if auth:
        raw = f"{auth[0]}:{auth[1]}".encode("utf-8")
        headers["Authorization"] = "Basic " + base64.b64encode(raw).decode("ascii")
    request = Request(url, data=data, headers=headers)
    with urlopen(request, timeout=8) as response:
        body = response.read().decode("utf-8")
        return response.status, json.loads(body) if body else {}


def wait_for(label: str, check, attempts: int = 36) -> None:
    last_error = None
    for attempt in range(1, attempts + 1):
        try:
            check()
            print(f"PASS: {label}")
            return
        except (OSError, ValueError, HTTPError, URLError, TimeoutError) as exc:
            last_error = exc
            print(f"Waiting for {label} ({attempt}/{attempts}): {exc}")
            time.sleep(5)
    raise RuntimeError(f"{label} did not become ready: {last_error}")


def check_zabbix() -> None:
    status, body = request_json(ZABBIX_API_URL, {
        "jsonrpc": "2.0", "method": "apiinfo.version", "params": {}, "id": 1
    })
    if status != 200 or not str(body.get("result", "")).startswith("8.0"):
        raise RuntimeError(f"Unexpected Zabbix API response: {body}")


def check_grafana_health() -> None:
    status, body = request_json(GRAFANA_URL.rstrip("/") + "/api/health")
    if status != 200 or body.get("database") != "ok":
        raise RuntimeError(f"Unexpected Grafana health response: {body}")


def check_datasource() -> None:
    status, body = request_json(
        GRAFANA_URL.rstrip("/") + "/api/datasources/uid/zabbix-ds",
        auth=(GRAFANA_USER, GRAFANA_PASSWORD),
    )
    if status != 200 or body.get("type") != "alexanderzobnin-zabbix-datasource":
        raise RuntimeError(f"Zabbix datasource not provisioned: {body}")


def main() -> int:
    wait_for("Zabbix 8.0 API", check_zabbix)
    wait_for("Grafana health", check_grafana_health)
    wait_for("Grafana Zabbix datasource", check_datasource)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise

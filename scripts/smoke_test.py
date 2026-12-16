#!/usr/bin/env python3
"""Smoke-test the Zabbix API, Grafana health endpoint and provisioned datasource."""
from __future__ import annotations

import base64
import json
import os
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import yaml

ROOT = Path(__file__).resolve().parents[1]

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
        except (OSError, ValueError, HTTPError, URLError, TimeoutError, RuntimeError) as exc:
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


def check_inventory() -> None:
    inventory = yaml.safe_load((ROOT / "inventory" / "hosts.yaml").read_text(encoding="utf-8"))
    login_status, login_body = request_json(ZABBIX_API_URL, {
        "jsonrpc": "2.0", "method": "user.login",
        "params": {
            "username": os.getenv("ZABBIX_API_USER", "Admin"),
            "password": os.getenv("ZABBIX_API_PASSWORD", "zabbix"),
        },
        "id": 2,
    })
    token = login_body.get("result")
    if login_status != 200 or not token:
        raise RuntimeError(f"Could not authenticate to Zabbix API: {login_body}")

    request = Request(
        ZABBIX_API_URL,
        data=json.dumps({
            "jsonrpc": "2.0", "method": "host.get",
            "params": {"output": ["host"], "selectParentTemplates": ["host"]},
            "id": 3,
        }).encode("utf-8"),
        headers={
            "Content-Type": "application/json-rpc",
            "Authorization": "Bearer " + token,
        },
    )
    with urlopen(request, timeout=20) as response:
        result = json.loads(response.read().decode("utf-8")).get("result", [])

    actual = {row["host"]: {item["host"] for item in row.get("parentTemplates", [])} for row in result}
    expected_hosts = {host["host"]: host for host in inventory["hosts"]}
    missing = sorted(set(expected_hosts) - set(actual))
    if missing:
        raise RuntimeError(f"Missing inventory hosts: {missing}")
    for host_name, expected in expected_hosts.items():
        linked = actual[host_name]
        if inventory["baseline_template"] not in linked:
            raise RuntimeError(f"{host_name} is missing the Linux baseline template.")
        app_template = expected.get("application_template")
        if app_template and app_template not in linked:
            raise RuntimeError(f"{host_name} is missing application template {app_template}.")
    app_count = sum(1 for host in expected_hosts.values() if host.get("application_template"))
    os_only_count = len(expected_hosts) - app_count
    if (len(expected_hosts), app_count, os_only_count) != (30, 20, 10):
        raise RuntimeError("Inventory totals changed; expected 30 hosts, 20 application hosts and 10 OS-only hosts.")
    print("PASS: all 30 hosts are registered with Linux baseline; 20 also have their application template.")


def main() -> int:
    wait_for("Zabbix 8.0 API", check_zabbix)
    wait_for("Grafana health", check_grafana_health)
    wait_for("Grafana Zabbix datasource", check_datasource)
    wait_for("30-host Zabbix inventory", check_inventory, attempts=3)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise

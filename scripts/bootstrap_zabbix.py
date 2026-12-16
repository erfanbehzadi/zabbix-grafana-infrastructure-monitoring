#!/usr/bin/env python3
"""Import official Zabbix 8.0 templates and provision the demonstration inventory."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from typing import Any

import requests
import yaml

ROOT = Path(__file__).resolve().parents[1]
API_URL = os.getenv("ZABBIX_API_URL", "http://localhost:8080/api_jsonrpc.php")
API_USER = os.getenv("ZABBIX_API_USER", "Admin")
API_PASSWORD = os.getenv("ZABBIX_API_PASSWORD", "zabbix")
INVENTORY_PATH = ROOT / "inventory" / "hosts.yaml"
CATALOG_PATH = ROOT / "templates" / "catalog.yaml"
UPSTREAM_RAW = "https://raw.githubusercontent.com/zabbix/zabbix/release/8.0/"


class ZabbixAPI:
    def __init__(self, url: str, username: str, password: str) -> None:
        self.url = url
        self.session = requests.Session()
        self.request_id = 0
        token = self._request("user.login", {"username": username, "password": password}, authenticated=False)
        if not isinstance(token, str) or not token:
            raise RuntimeError("Zabbix API login did not return an authentication token.")
        self.token = token

    def _request(self, method: str, params: Any, authenticated: bool = True) -> Any:
        self.request_id += 1
        headers = {"Content-Type": "application/json-rpc"}
        if authenticated and getattr(self, "token", None):
            headers["Authorization"] = "Bearer " + self.token
        response = self.session.post(
            self.url,
            json={"jsonrpc": "2.0", "method": method, "params": params, "id": self.request_id},
            headers=headers,
            timeout=45,
        )
        response.raise_for_status()
        payload = response.json()
        if "error" in payload:
            error = payload["error"]
            raise RuntimeError(f"Zabbix API {method} failed: {error.get('message')} - {error.get('data')}")
        return payload.get("result")

    def call(self, method: str, params: Any) -> Any:
        return self._request(method, params)


def fetch_official_template(path: str) -> str:
    response = requests.get(UPSTREAM_RAW + path, timeout=45)
    response.raise_for_status()
    source = response.text
    parsed = yaml.safe_load(source)
    version = str(parsed.get("zabbix_export", {}).get("version", ""))
    if version != "8.0":
        raise RuntimeError(f"Refusing template {path}: expected export version 8.0, got {version!r}")
    return source


def import_templates(api: ZabbixAPI, catalog: dict[str, Any]) -> dict[str, int]:
    rules = {
        "template_groups": {"createMissing": True, "updateExisting": True},
        "templates": {"createMissing": True, "updateExisting": True},
        "templateLinkage": {"createMissing": True},
        "items": {"createMissing": True, "updateExisting": True},
        "discoveryRules": {"createMissing": True, "updateExisting": True},
        "triggers": {"createMissing": True, "updateExisting": True},
        "graphs": {"createMissing": True, "updateExisting": True},
        "valueMaps": {"createMissing": True, "updateExisting": True},
    }
    imported: dict[str, int] = {}
    for item in catalog["templates"]:
        source = fetch_official_template(item["path"])
        api.call("configuration.import", {"format": "yaml", "source": source, "rules": rules})
        found = api.call("template.get", {
            "output": ["templateid", "host", "name"],
            "filter": {"host": [item["name"]]},
        })
        if not found:
            raise RuntimeError(f"Template import completed but template was not found: {item['name']}")
        imported[item["name"]] = int(found[0]["templateid"])
        print(f"Imported: {item['name']}")
    return imported


def ensure_host_group(api: ZabbixAPI, name: str) -> int:
    found = api.call("hostgroup.get", {"output": ["groupid", "name"], "filter": {"name": [name]}})
    if found:
        return int(found[0]["groupid"])
    created = api.call("hostgroup.create", {"name": name})
    return int(created["groupids"][0])


def build_macros(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    for entry in entries:
        macro = {"macro": entry["macro"], "value": entry.get("value", "")}
        if entry.get("secret_env"):
            macro["value"] = os.getenv(entry["secret_env"], "CHANGE_ME")
            macro["type"] = 1 if entry.get("secret", True) else 0
            if macro["value"] == "CHANGE_ME":
                print(f"WARNING: {entry['secret_env']} is unset; {entry['macro']} is a placeholder.")
        elif entry.get("secret"):
            macro["type"] = 1
        result.append(macro)
    return result


def provision_hosts(api: ZabbixAPI, inventory: dict[str, Any], template_ids: dict[str, int]) -> None:
    baseline_name = inventory["baseline_template"]
    group_names = {inventory["baseline_group"]}
    for host in inventory["hosts"]:
        if host.get("service_group"):
            group_names.add(host["service_group"])
    group_ids = {name: ensure_host_group(api, name) for name in sorted(group_names)}

    for host in inventory["hosts"]:
        template_names = [baseline_name]
        if host.get("application_template"):
            template_names.append(host["application_template"])
        templates = [{"templateid": str(template_ids[name])} for name in template_names]
        groups = [{"groupid": str(group_ids[inventory["baseline_group"]])}]
        if host.get("service_group"):
            groups.append({"groupid": str(group_ids[host["service_group"]])})

        interfaces = [{
            "type": 1, "main": 1, "useip": 0, "ip": "",
            "dns": host["dns"], "port": "10050",
        }]
        if int(host.get("jmx_port", 0)) > 0:
            interfaces.append({
                "type": 4, "main": 1, "useip": 0, "ip": "",
                "dns": host["dns"], "port": str(host["jmx_port"]),
            })

        parameters = {
            "host": host["host"],
            "name": host["name"],
            "groups": groups,
            "templates": templates,
            "macros": build_macros(host.get("macros", [])),
            "tags": [
                {"tag": "platform", "value": "linux"},
                {"tag": "service", "value": host.get("service") or "linux-only"},
            ],
        }
        existing = api.call("host.get", {
            "output": ["hostid", "host"],
            "filter": {"host": [host["host"]]},
        })
        if existing:
            parameters["hostid"] = existing[0]["hostid"]
            api.call("host.update", parameters)
            print(f"Updated host: {host['host']}")
        else:
            parameters["interfaces"] = interfaces
            parameters["inventory_mode"] = 0
            api.call("host.create", parameters)
            print(f"Created host: {host['host']}")

    print(f"Provisioned {len(inventory['hosts'])} hosts.")


def main() -> int:
    if not API_PASSWORD:
        print("Set ZABBIX_API_PASSWORD before running bootstrap.", file=sys.stderr)
        return 2
    inventory = yaml.safe_load(INVENTORY_PATH.read_text(encoding="utf-8"))
    catalog = yaml.safe_load(CATALOG_PATH.read_text(encoding="utf-8"))
    if str(catalog.get("zabbix_version")) != "8.0":
        raise RuntimeError("This bootstrap is pinned to Zabbix template export version 8.0.")

    api = None
    for attempt in range(1, 25):
        try:
            api = ZabbixAPI(API_URL, API_USER, API_PASSWORD)
            break
        except (requests.RequestException, RuntimeError) as exc:
            if attempt == 24:
                raise
            print(f"Waiting for Zabbix API initialization ({attempt}/24): {exc}")
            time.sleep(5)
    if api is None:
        raise RuntimeError("Unable to connect to the Zabbix API.")

    template_ids = import_templates(api, catalog)
    provision_hosts(api, inventory, template_ids)
    print("Bootstrap completed. Replace the sample .test DNS records and configure agents for live metrics.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

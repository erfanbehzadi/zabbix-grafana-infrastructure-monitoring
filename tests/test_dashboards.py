import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DASHBOARD_DIR = ROOT / "grafana" / "dashboards"


def load_dashboards():
    files = sorted(DASHBOARD_DIR.glob("*.json"))
    return files, [json.loads(path.read_text(encoding="utf-8")) for path in files]


def test_exactly_two_dashboards_are_provisioned():
    files, dashboards = load_dashboards()
    assert len(files) == 2
    assert {dashboard["title"] for dashboard in dashboards} == {
        "Infrastructure Overview", "Application Overview"
    }


def test_every_metric_panel_uses_the_provisioned_zabbix_datasource():
    _, dashboards = load_dashboards()
    for dashboard in dashboards:
        assert dashboard["templating"]["list"]
        for panel in dashboard["panels"]:
            assert panel["datasource"]["uid"] == "zabbix-ds"
            assert panel["targets"]
            assert panel["targets"][0]["datasource"]["uid"] == "zabbix-ds"


def test_dashboards_use_group_and_host_variables():
    _, dashboards = load_dashboards()
    for dashboard in dashboards:
        names = {variable["name"] for variable in dashboard["templating"]["list"]}
        assert "host" in names
    infra = next(d for d in dashboards if d["title"] == "Infrastructure Overview")
    app = next(d for d in dashboards if d["title"] == "Application Overview")
    assert "group" in {v["name"] for v in infra["templating"]["list"]}
    assert "service_group" in {v["name"] for v in app["templating"]["list"]}

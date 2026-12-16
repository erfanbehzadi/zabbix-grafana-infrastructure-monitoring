from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]
CATALOG = yaml.safe_load((ROOT / "templates" / "catalog.yaml").read_text(encoding="utf-8"))


def test_catalog_is_pinned_to_zabbix_80():
    assert CATALOG["zabbix_version"] == "8.0"
    assert CATALOG["upstream_ref"] == "release/8.0"


def test_catalog_contains_baseline_and_eight_application_templates():
    templates = CATALOG["templates"]
    assert len(templates) == 9
    assert sum(item["role"] == "baseline" for item in templates) == 1
    assert sum(item["role"] == "application" for item in templates) == 8
    assert all(item["path"].endswith(".yaml") for item in templates)
    assert all("templates/" in item["path"] for item in templates)


def test_catalog_includes_official_postgresql_active_template_for_zabbix_80():
    names = {item["name"] for item in CATALOG["templates"]}
    assert "PostgreSQL by Zabbix agent active" in names
    assert "PostgreSQL by Zabbix agent 2" not in names

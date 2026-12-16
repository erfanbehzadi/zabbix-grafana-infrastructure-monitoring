from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = yaml.safe_load((ROOT / "inventory" / "hosts.yaml").read_text(encoding="utf-8"))


def test_inventory_contains_exactly_thirty_unique_hosts():
    hosts = INVENTORY["hosts"]
    assert len(hosts) == 30
    assert len({host["host"] for host in hosts}) == 30
    assert len({host["dns"] for host in hosts}) == 30


def test_all_hosts_have_linux_baseline_and_ten_are_os_only():
    hosts = INVENTORY["hosts"]
    assert INVENTORY["baseline_template"] == "Linux by Zabbix agent"
    application_hosts = [host for host in hosts if host["application_template"]]
    os_only_hosts = [host for host in hosts if not host["application_template"]]
    assert len(application_hosts) == 20
    assert len(os_only_hosts) == 10
    assert all(host["service"] == "linux-only" for host in os_only_hosts)


def test_application_service_distribution_matches_design():
    counts = {}
    for host in INVENTORY["hosts"]:
        if host["application_template"]:
            counts[host["service"]] = counts.get(host["service"], 0) + 1
    assert counts == {
        "mysql": 3, "postgresql": 3, "nginx": 3, "apache": 3,
        "redis": 2, "mongodb": 2, "rabbitmq": 2, "java": 2,
    }


def test_every_java_host_has_jmx_interface_port():
    java_hosts = [host for host in INVENTORY["hosts"] if host["service"] == "java"]
    assert len(java_hosts) == 2
    assert all(host["jmx_port"] == 12345 for host in java_hosts)


def test_service_hosts_have_application_group_and_template():
    for host in INVENTORY["hosts"]:
        if host["application_template"]:
            assert host["service_group"].startswith("Applications/")
            assert host["application_template"]
        else:
            assert host["service_group"] == ""

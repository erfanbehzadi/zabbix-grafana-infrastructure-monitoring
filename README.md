# Zabbix + Grafana Infrastructure Monitoring

A 30-host monitoring lab built with Zabbix 8.0 LTS and Grafana. Every host receives Linux infrastructure monitoring; 20 application hosts also receive an official Zabbix application template.

![Zabbix](https://img.shields.io/badge/Zabbix-8.0_LTS-red?logo=zabbix)
![Grafana](https://img.shields.io/badge/Grafana-13.3-orange?logo=grafana)
![Docker Compose](https://img.shields.io/badge/Docker-Compose-blue?logo=docker)
![CI](https://github.com/erfanbehzadi/zabbix-grafana-infrastructure-monitoring/actions/workflows/ci.yml/badge.svg)
![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)

**Quick navigation:** [Scope](#scope) · [Architecture](#architecture) · [Dashboards](#dashboards) · [Start the stack](#start-the-monitoring-stack) · [Connect real hosts](#connect-real-monitored-hosts) · [Validation](#validation)

> **Demo scope:** The 30 inventory entries use reserved example hostnames. CI validates the monitoring control plane; it does not pretend to collect live metrics from those placeholder hosts. Connect reachable Linux systems to see real host data.

## Scope

| Host category | Count | Monitoring |
|---|---:|---|
| Linux infrastructure only | 10 | CPU, memory, load, filesystems, disk I/O, network, uptime and agent availability |
| MySQL | 3 | Linux metrics + MySQL metrics |
| PostgreSQL | 3 | Linux metrics + PostgreSQL metrics |
| Nginx | 3 | Linux metrics + Nginx status and process metrics |
| Apache | 3 | Linux metrics + Apache mod_status and process metrics |
| Redis | 2 | Linux metrics + Redis metrics |
| MongoDB | 2 | Linux metrics + MongoDB metrics |
| RabbitMQ | 2 | Linux metrics + RabbitMQ management API metrics |
| Java applications | 2 | Linux metrics + generic Java JMX metrics |
| **Total** | **30** | **30 infrastructure + 20 application integrations** |

All application integrations use templates distributed by the official Zabbix 8.0 repository. PostgreSQL uses the official active-agent template for 8.0; it needs `psql`, `pg_isready`, and the template's UserParameter files on the monitored host. Java monitoring uses the official Generic Java JMX template and Zabbix Java Gateway.

## Architecture

```mermaid
flowchart TB
    subgraph HOSTS["30 Linux hosts"]
      direction LR
      BASE["All 30 hosts<br/>Zabbix Agent 2<br/>Linux template"]
      APPS["20 application hosts<br/>MySQL · PostgreSQL · Nginx<br/>Apache · Redis · MongoDB<br/>RabbitMQ · Java JMX"]
    end

    BASE --> SERVER["Zabbix Server 8.0 LTS"]
    APPS --> SERVER
    SERVER <--> DB[("PostgreSQL 17")]
    SERVER <--> JGW["Zabbix Java Gateway"]
    SERVER --> API["Zabbix API"]
    API --> GRAFANA["Grafana 13.3<br/>Zabbix data-source plugin"]
    GRAFANA --> D1["Infrastructure Overview"]
    GRAFANA --> D2["Application Overview"]
```

## Dashboards

Only two provisioned dashboards are included:

1. **Infrastructure Overview** — one place to inspect the 30-host fleet, CPU, memory, filesystem usage, network traffic and uptime. Group and host variables keep the view navigable.
2. **Application Overview** — filter by application group and host to inspect service-level signals such as status, connections, queues, throughput and response time.

Panels query Zabbix items dynamically. Some service-specific panels remain empty until the corresponding application endpoint, credentials and agent plugin are configured on the real host.

## Repository layout

```text
.
├── compose.yaml
├── inventory/
│   └── hosts.yaml
├── templates/
│   └── catalog.yaml
├── scripts/
│   ├── bootstrap_zabbix.py
│   └── smoke_test.py
├── grafana/
│   ├── provisioning/
│   │   ├── dashboards/dashboards.yaml
│   │   └── datasources/zabbix.yaml
│   └── dashboards/
│       ├── infrastructure-overview.json
│       └── application-overview.json
├── tests/
└── .github/workflows/ci.yml
```

## Start the monitoring stack

Requirements: Docker Engine, Docker Compose v2, Python 3.11+.

1. Copy the example environment file and replace the demo passwords.

   ```bash
   cp .env.example .env
   ```

2. Start Zabbix, PostgreSQL, Java Gateway and Grafana.

   ```bash
   docker compose up -d
   docker compose ps
   ```

3. Open the interfaces:

   - Zabbix: [http://localhost:8080](http://localhost:8080)
   - Grafana: [http://localhost:3000](http://localhost:3000)

   The demo Zabbix login is `Admin / zabbix`; Grafana credentials are read from `.env`. Change the Zabbix administrator password in the UI and keep `ZABBIX_API_PASSWORD` aligned with it so Grafana can authenticate.

4. Install the bootstrap dependencies and load the official templates plus the 30-host inventory.

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   set -a
   source .env
   set +a
   python scripts/bootstrap_zabbix.py
   ```

The bootstrap is idempotent: it imports the selected upstream templates, creates the host groups, then creates or updates the 30 inventory hosts. All 30 hosts link **Linux by Zabbix agent**. Application hosts additionally link the template listed for their service.

## Connect real monitored hosts

The inventory uses reserved `.test` DNS names. Replace these with actual DNS names or addresses before expecting live data. Install Zabbix Agent 2 on every Linux host and configure:

- `Server`: address of the Zabbix server for passive checks.
- `ServerActive`: address of the Zabbix server for active checks.
- `Hostname`: exact technical host value from `inventory/hosts.yaml`.
- Agent 2 plugins for MySQL, Redis and MongoDB where applicable.
- Nginx `stub_status`, Apache `mod_status`, and RabbitMQ's management plugin where applicable.
- For PostgreSQL, install `psql` and `pg_isready`, then deploy the official template's `postgresql/` UserParameter directory and `template_db_postgresql.conf` file.
- For Java, enable JMX on the application and permit access from the Zabbix Java Gateway. The demo JMX port is `12345`.

Application monitor credentials are supplied through environment variables in `.env`; they are not stored in the inventory. Give each monitoring account only the permissions required by its official template. The demo inventory reuses one credential per service type for simplicity; a real deployment should use unique credentials per instance or a secret manager.

## Network and security notes

- The Compose stack binds the web interfaces and trapper port to `127.0.0.1` by default.
- For remote agents, change `ZABBIX_TRAPPER_BIND` to the monitoring server's private interface address and allow TCP/10051 only from monitored networks. Configure passive-agent access to TCP/10050 accordingly.
- Do not expose PostgreSQL to the public network.
- Change all demo passwords, use TLS/PSK or certificates for agent communication, and create a dedicated read-only Zabbix user or API token for Grafana before production use.
- The default Grafana datasource uses Zabbix API authentication; it does not need direct database access.

## Validation

GitHub Actions validates the Compose model, inventory counts and host uniqueness, the official-template catalog, and both dashboard JSON files. It then starts the monitoring stack and checks the Zabbix API, Grafana health endpoint and provisioned datasource.

The workflow tests the monitoring control plane in CI. It does not claim to collect real metrics from the 30 placeholder hosts; live metric collection requires reachable Linux hosts and the service-specific setup above.

## Official template sources

All imported templates are downloaded from the official Zabbix `release/8.0` source tree at bootstrap time. See [templates/catalog.yaml](templates/catalog.yaml) for the exact template names and upstream paths.

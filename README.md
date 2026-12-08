<h1 align="center">SensorVigil</h1>

<p align="center">
  <b>Real-time IoT monitoring with streaming anomaly detection.</b><br>
  MQTT and HTTP ingest · FastAPI · PostgreSQL · React dashboard in the ISA-101 HMI style
</p>

<p align="center">
  <a href="https://github.com/ahmed2za/sensorvigil/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/ahmed2za/sensorvigil/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="Coverage 97%" src="https://img.shields.io/badge/coverage-97%25-2f7d4f">
  <img alt="Python 3.12+" src="https://img.shields.io/badge/python-3.12%2B-3a4440">
  <img alt="mypy strict" src="https://img.shields.io/badge/mypy-strict-3a4440">
  <img alt="TypeScript strict" src="https://img.shields.io/badge/typescript-strict-3a4440">
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-3a4440"></a>
</p>

![SensorVigil dashboard: device table, trend chart with the normal band, and the anomaly list](docs/dashboard.png)

SensorVigil watches a fleet of IoT sensors and tells you when one of them
starts behaving differently. Devices publish telemetry over MQTT or HTTP.
A FastAPI backend stores every reading in PostgreSQL and scores it with a
rolling z-score detector the moment it arrives, so spikes and drifts are
flagged in about a second, with no model training. A React dashboard shows
the fleet live over WebSockets.

## Features

- **Streaming anomaly detection** per device and metric. It resists baseline
  poisoning and adapts to real level changes.
- **Two ingest paths, one pipeline:** MQTT (Mosquitto) and an HTTP API share
  the same ingestion service.
- **Device authentication:** a key per device, stored only as a SHA-256 hash,
  plus an admin token for provisioning and key rotation.
- **Operator dashboard** built on the ISA-101 high-performance HMI practice
  from industrial control rooms. Normal states stay grey, and colour appears
  only when something needs a person. Every colour comes with a shape
  (■ alarm, ▲ caution, ○ offline), so it reads for colour-blind users too.
- **Production habits:** Alembic migrations, structured JSON logs, Prometheus
  metrics, data retention, a non-root Docker image, and CI that boots the full
  stack.
- **Clean architecture:** domain, services and adapters behind typed ports,
  with 97% test coverage and `mypy --strict`.

## Architecture

```mermaid
flowchart LR
    S[Sensor fleet<br/>simulator or ESP32] -- "MQTT devices/&lt;id&gt;/telemetry" --> B[(Mosquitto)]
    S -. "HTTP + device key" .-> R
    subgraph Backend [FastAPI backend]
        direction LR
        subgraph Adapters
            M[MQTT subscriber]
            R[REST routes]
            WS[WebSocket broadcaster]
            SQL[SQL Unit of Work]
        end
        subgraph Services
            IS[IngestionService]
            DS[DeviceService]
            HS[HistoryService]
        end
        subgraph Domain
            DET[RollingZScoreDetector]
            MOD[Models · Ports · Errors]
        end
    end
    B --> M --> IS
    R --> IS & DS & HS
    IS --> DET
    IS -- events after commit --> WS
    SQL --> P[(PostgreSQL)]
    WS -- live --> UI[React dashboard]
    R -- history --> UI
```

The backend has three layers, and dependencies point inward only:

- **Domain** (`sensorvigil/domain`) has immutable models, the detector, and
  the *ports*: `Protocol` interfaces for repositories, the unit of work and
  event publishing. It imports nothing from FastAPI, SQLAlchemy or paho.
- **Services** (`sensorvigil/services`) hold the use cases: register a device,
  ingest telemetry, query history. They depend on ports only, so unit tests
  run them against in-memory fakes.
- **Adapters** (`sensorvigil/adapters`) connect the ports to SQLAlchemy,
  MQTT, HTTP, WebSockets and Prometheus.

`container.py` is the composition root: the one place where concrete
classes are chosen and wired. The reasons for each choice are written down as
Architecture Decision Records in [`docs/adr`](docs/adr).

## Quick start

Requires Docker.

```bash
cp .env.example .env        # set POSTGRES_PASSWORD and ADMIN_TOKEN
docker compose up --build
```

- Dashboard: <http://localhost:8000>
- API docs (OpenAPI): <http://localhost:8000/docs>
- Prometheus metrics: <http://localhost:8000/metrics>

Compose starts the Mosquitto broker, PostgreSQL, the backend (which runs
`alembic upgrade head` before serving) and a simulator. The simulator
registers six virtual sensors through the admin API, then streams readings
with spikes and drifts injected on purpose.

### Run without Docker

Backend (Python 3.12+, [uv](https://docs.astral.sh/uv/)), using SQLite:

```bash
cd backend
uv sync
uv run alembic upgrade head
ADMIN_TOKEN=dev-admin uv run uvicorn --factory sensorvigil.adapters.web.app:build --port 8000
```

Simulator, in a second terminal:

```bash
python simulator/simulator.py --transport http --admin-token dev-admin
```

Dashboard with hot reload, in a third terminal (Node 22). Vite sends `/api`
and `/ws` to the backend:

```bash
cd frontend
npm ci
npm run dev                 # http://localhost:5173
```

## Device authentication

| Who | How |
|---|---|
| Operator | `ADMIN_TOKEN` as a Bearer token to register devices and rotate keys |
| Device | Its own API key as a Bearer token on `POST /api/devices/{id}/telemetry` |

A key is 256 random bits from `secrets.token_urlsafe` and is shown once at
registration. The database stores only its SHA-256 hash, and keys are
compared in constant time. An unknown device and a wrong key return the same
`401`, so the API does not reveal which device IDs exist. Read endpoints are
open on purpose for the dashboard, so the service must not be exposed to the
internet as is. See [ADR 0002](docs/adr/0002-device-authentication.md).

## Anomaly detection

Each `(device, metric)` series keeps a rolling window of recent normal
values. A reading is anomalous when its z-score `|x − mean| / std` is above
the threshold (3.5 by default).

| Problem on real sensor data | How the detector handles it |
|---|---|
| A spike inflates the baseline and hides the next spike | Anomalous values never enter the window |
| A real change in level (heater on, sensor moved) would alert forever | After 5 anomalies in a row the window resets and learns again |
| A flat signal gives `std = 0` | The standard deviation has a small floor |
| Unbounded device IDs could exhaust memory | The number of tracked series is capped |

Scoring costs O(window) per reading and needs no training step. The detector
is thread-safe because MQTT and HTTP ingest run on different threads. The
dashboard draws the same mean ± 3.5σ band on the trend chart, so an operator
can see why a point was flagged. See [ADR 0003](docs/adr/0003-streaming-anomaly-detection.md).

## API

| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/api/devices` | admin | Register a device and return its API key once |
| `POST` | `/api/devices/{id}/rotate-key` | admin | Issue a new key; the old one stops working |
| `POST` | `/api/devices/{id}/telemetry` | device | Ingest `{"ts": "...", "metrics": {"temperature": 21.5}}` |
| `GET` | `/api/devices` | | Devices with last seen time and online status |
| `GET` | `/api/devices/{id}/readings?metric=&limit=` | | Recent readings, oldest first |
| `GET` | `/api/anomalies?device_id=&limit=` | | Recent anomalies, newest first |
| `GET` | `/api/stats` | | Device, reading and anomaly counts |
| `GET` | `/api/health` | | Liveness and MQTT connection state |
| `GET` | `/metrics` | | Prometheus metrics |
| `WS` | `/ws` | | Live `telemetry` and `anomaly` events |

Readings dated more than 5 minutes in the future are rejected. Readings
older than `RETENTION_DAYS` are deleted every hour.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./sensorvigil.db` | SQLAlchemy URL |
| `ADMIN_TOKEN` | unset | Admin Bearer token; admin routes return 503 when unset |
| `MQTT_ENABLED` | `false` | Subscribe to the broker |
| `MQTT_HOST` / `MQTT_PORT` | `localhost` / `1883` | Broker address |
| `ANOMALY_WINDOW` | `60` | Readings kept per series |
| `ANOMALY_MIN_SAMPLES` | `20` | Warm-up before scoring |
| `ANOMALY_Z_THRESHOLD` | `3.5` | Alert threshold |
| `ONLINE_WINDOW_SECONDS` | `30` | A device counts as online if seen within this window |
| `RETENTION_DAYS` | `7` | How long readings and anomalies are kept |
| `LOG_JSON` / `LOG_LEVEL` | `true` / `INFO` | Structured JSON logs |
| `FRONTEND_DIST` | unset | Folder with the built dashboard to serve at `/` |

## Quality gates

| Check | Backend | Frontend |
|---|---|---|
| Lint and format | `ruff` | `tsc` with unused code as errors |
| Types | `mypy --strict` | TypeScript strict, no `any` |
| Tests | `pytest`, coverage gate at 90% | `vitest` on the state reducer |

```bash
cd backend && uv run ruff check . ../simulator && uv run mypy && uv run pytest --cov
cd frontend && npm run typecheck && npm test
```

Backend tests run in two groups. Unit tests drive the services through
in-memory fakes. Integration tests run real Alembic migrations (upgrade and
downgrade), the HTTP and WebSocket API, and MQTT message handling. CI runs
both stacks, then boots the full Compose stack and checks that telemetry
reaches the database, that metrics are exposed, and that the dashboard is
served.

## Project layout

```
backend/
  src/sensorvigil/
    domain/          models, detector, security, ports (Protocols), errors
    services/        DeviceService, IngestionService, HistoryService
    adapters/
      persistence/   SQLAlchemy tables, repositories, Unit of Work
      messaging/     MQTT subscriber
      web/           FastAPI app, routes, schemas, WebSocket broadcaster
      metrics.py     Prometheus metrics
    container.py     composition root
  migrations/        Alembic
  tests/             unit/ and integration/
frontend/
  src/
    api/             typed client and live WebSocket hook
    state/           fleet reducer (pure, unit tested)
    components/      device table, trend chart, alarm list
    styles/          design tokens and layout
simulator/           virtual sensor fleet with fault injection
docs/adr/            architecture decision records
```

## Roadmap

- [ ] ESP32 firmware (C++, PlatformIO) sending real sensor data
- [ ] MQTT authentication and TLS between devices and the broker
- [ ] TimescaleDB hypertables for long-term storage
- [ ] Multivariate detection (Isolation Forest) across the metrics of one device
- [ ] Alert notifications by email or Telegram
- [ ] Deploy to AWS with Terraform

## License

[MIT](LICENSE) © 2026 Ahmed Mutaz

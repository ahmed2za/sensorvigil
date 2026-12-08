# 1. Layered architecture with ports

Date: 2026-12-08 · Status: accepted

## Context
Version 1 put SQL, validation, detection and HTTP handling in the same few functions. That was
fast to write but hard to test without a database and hard to extend (a second detector or a
second transport meant editing route handlers).

## Decision
Split the backend into four layers, with dependencies pointing inward:

| Layer | Holds | Knows about |
|---|---|---|
| `domain` | entities, detector, errors, ports (`Protocol`s) | nothing outside the standard library |
| `services` | use cases: register device, ingest, query history | domain |
| `adapters` | SQLAlchemy, MQTT, FastAPI, Prometheus | services, domain |
| `container` | wiring of concrete classes | everything |

Persistence goes through a Unit of Work so one ingest (device update, readings, anomalies) is one
transaction. Services receive their dependencies through the constructor.

## Consequences
- Service tests run against in-memory fakes in milliseconds; adapter tests use real SQLite.
- Adding a transport (CoAP, AMQP) or a detector means one new class and one line in `container.py`.
- More files than v1. We do not add an interface unless it has a second implementation or a test seam.

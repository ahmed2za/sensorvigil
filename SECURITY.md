# Security policy

## Reporting a vulnerability

Please do not open a public issue for security problems. Use GitHub's
[private vulnerability reporting](../../security/advisories/new) on this
repository instead. You will get a reply within 7 days.

## Scope and known limits

SensorVigil is a portfolio project, not a hardened product. These limits are
deliberate and documented in [ADR 0002](docs/adr/0002-device-authentication.md):

- Read endpoints (`GET /api/*`, `/ws`, `/metrics`) are not authenticated.
  Do not expose the service to the internet without a reverse proxy that adds
  authentication.
- The bundled Mosquitto config allows anonymous clients and is for local
  development only. MQTT authentication and TLS are on the roadmap.
- Device keys travel as Bearer tokens, so HTTP ingest must run behind TLS
  outside a local network.

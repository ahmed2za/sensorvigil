# 2. Per-device API keys

Date: 2026-12-08 · Status: accepted

## Context
In v1 anyone who could reach the API could write telemetry for any device id, which makes every
chart and alert untrustworthy.

## Decision
- An operator registers each device with the admin token and receives a 256-bit random API key, once.
- Only the SHA-256 hash is stored. A slow password hash (bcrypt, Argon2) is unnecessary because the
  key is random, not human-chosen; comparisons are constant-time.
- HTTP devices send `Authorization: Bearer <key>`. An unknown device and a wrong key get the same
  401, so the API does not reveal which device ids exist.
- Keys can be rotated; the old key stops working immediately.
- Reads are public on purpose in this version: device lists, readings, anomalies, `/ws` and
  `/metrics` need no credentials, so the dashboard works without a login. Do not expose the
  service to the internet as is; put it behind a VPN or a reverse proxy with authentication.
- MQTT: the backend drops messages from unregistered devices. Per-device authentication at the
  broker is not implemented yet: the development broker allows anonymous clients.

## Consequences
- Telemetry over HTTP is authenticated end to end; reading data is not (see above).
- MQTT is only as trusted as the network the broker sits on. The next step is per-device
  client certificates (mutual TLS) with topic ACLs, tracked in the roadmap.

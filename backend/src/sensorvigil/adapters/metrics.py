"""Prometheus metrics.

Each app instance owns its own registry, so tests can build many apps in
one process without "duplicated timeseries" errors.
"""

from __future__ import annotations

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, generate_latest

from sensorvigil.services.ingestion import IngestResult


class Metrics:
    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self.readings = Counter(
            "sensorvigil_readings_ingested", "Readings stored", ["transport"], registry=self.registry
        )
        self.anomalies = Counter(
            "sensorvigil_anomalies_detected", "Anomalies flagged", ["metric"], registry=self.registry
        )
        self.rejected = Counter(
            "sensorvigil_messages_rejected",
            "Messages refused before ingestion",
            ["transport", "reason"],
            registry=self.registry,
        )
        self.ingest_seconds = Histogram(
            "sensorvigil_ingest_duration_seconds",
            "Time to ingest one message",
            ["transport"],
            buckets=(0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 1.0),
            registry=self.registry,
        )
        self.live_clients = Gauge("sensorvigil_live_clients", "Connected WebSocket clients", registry=self.registry)

    def record_ingest(self, transport: str, result: IngestResult) -> None:
        self.readings.labels(transport).inc(result.stored)
        for anomaly in result.anomalies:
            self.anomalies.labels(anomaly.metric).inc()

    def record_rejected(self, transport: str, reason: str) -> None:
        self.rejected.labels(transport, reason).inc()

    def exposition(self) -> bytes:
        return generate_latest(self.registry)

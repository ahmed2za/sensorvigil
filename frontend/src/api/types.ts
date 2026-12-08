// Shapes of the backend's JSON. Kept in one place so a contract change breaks the build, not the UI.

export type Metric = "temperature" | "humidity" | "power";
export const METRICS: readonly Metric[] = ["temperature", "humidity", "power"];

export interface Device {
  id: string;
  created_at: string;
  last_seen: string | null;
  online: boolean;
}

export interface Reading {
  metric: string;
  value: number;
  ts: string;
}

export interface Anomaly {
  id: number;
  device_id: string;
  metric: string;
  value: number;
  score: number;
  ts: string;
}

export interface FleetStats {
  devices: number;
  readings: number;
  anomalies: number;
}

export interface TelemetryEvent {
  type: "telemetry";
  device_id: string;
  ts: string;
  metrics: Record<string, number>;
}

export type LiveEvent = TelemetryEvent | ({ type: "anomaly" } & Anomaly);

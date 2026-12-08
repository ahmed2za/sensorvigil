// Dashboard state as a pure reducer: every change the UI shows is one testable transition.
import { METRICS, type Anomaly, type Device, type Metric, type Reading, type TelemetryEvent } from "../api/types";

export const SPARKLINE_POINTS = 40;
export const TREND_POINTS = 300;
export const MAX_ALARMS = 50;
/** An anomaly keeps its device in alarm for this long. */
export const ALARM_HOLD_MS = 5 * 60_000;
/** Scores at or above this are priority 1 (alarm); below it, priority 2 (caution). */
export const ALARM_SCORE = 8;

export interface Point {
  t: number;
  v: number;
}

export interface DeviceRow {
  id: string;
  online: boolean;
  latest: Partial<Record<Metric, number>>;
  history: Record<Metric, number[]>;
}

export interface Trend {
  deviceId: string;
  metric: Metric;
  points: Point[];
  marks: Point[];
}

export interface FleetState {
  devices: Record<string, DeviceRow>;
  alarms: Anomaly[]; // newest first
  trend: Trend | null;
}

export type FleetAction =
  | { type: "loaded"; devices: Device[]; readings: Record<string, Reading[]>; alarms: Anomaly[] }
  | { type: "statusRefreshed"; devices: Device[] }
  | { type: "telemetry"; event: TelemetryEvent }
  | { type: "anomaly"; anomaly: Anomaly }
  | { type: "trendLoaded"; deviceId: string; metric: Metric; readings: Reading[]; anomalies: Anomaly[] };

export const initialFleet: FleetState = { devices: {}, alarms: [], trend: null };

const isMetric = (name: string): name is Metric => (METRICS as readonly string[]).includes(name);
const emptyHistory = (): Record<Metric, number[]> => ({ temperature: [], humidity: [], power: [] });
const tail = <T>(items: T[], n: number): T[] => (items.length > n ? items.slice(items.length - n) : items);

function rowFrom(device: Device, readings: Reading[] = []): DeviceRow {
  const row: DeviceRow = { id: device.id, online: device.online, latest: {}, history: emptyHistory() };
  for (const r of readings) {
    if (!isMetric(r.metric)) continue;
    row.history[r.metric].push(r.value);
    row.latest[r.metric] = r.value;
  }
  for (const m of METRICS) row.history[m] = tail(row.history[m], SPARKLINE_POINTS);
  return row;
}

function applyTelemetry(row: DeviceRow, metrics: Record<string, number>): DeviceRow {
  const latest = { ...row.latest };
  const history = { ...row.history };
  for (const [name, value] of Object.entries(metrics)) {
    if (!isMetric(name)) continue;
    latest[name] = value;
    history[name] = tail([...history[name], value], SPARKLINE_POINTS);
  }
  return { ...row, online: true, latest, history };
}

export function fleetReducer(state: FleetState, action: FleetAction): FleetState {
  switch (action.type) {
    case "loaded": {
      const devices: Record<string, DeviceRow> = {};
      for (const d of action.devices) devices[d.id] = rowFrom(d, action.readings[d.id]);
      return { ...state, devices, alarms: action.alarms.slice(0, MAX_ALARMS) };
    }

    case "statusRefreshed": {
      const devices = { ...state.devices };
      for (const d of action.devices) {
        const existing = devices[d.id];
        devices[d.id] = existing ? { ...existing, online: d.online } : rowFrom(d);
      }
      return { ...state, devices };
    }

    case "telemetry": {
      const { event } = action;
      const existing = state.devices[event.device_id];
      const row = existing ?? rowFrom({ id: event.device_id, online: true, created_at: event.ts, last_seen: event.ts });
      let trend = state.trend;
      const value = trend?.deviceId === event.device_id ? event.metrics[trend.metric] : undefined;
      if (trend && value !== undefined) {
        const points = tail([...trend.points, { t: Date.parse(event.ts), v: value }], TREND_POINTS);
        const firstT = points[0]?.t ?? 0;
        trend = { ...trend, points, marks: trend.marks.filter((m) => m.t >= firstT) };
      }
      return { ...state, devices: { ...state.devices, [event.device_id]: applyTelemetry(row, event.metrics) }, trend };
    }

    case "anomaly": {
      const { anomaly } = action;
      if (state.alarms.some((a) => a.id === anomaly.id)) return state;
      const alarms = [anomaly, ...state.alarms].slice(0, MAX_ALARMS);
      let trend = state.trend;
      if (trend && trend.deviceId === anomaly.device_id && trend.metric === anomaly.metric) {
        trend = { ...trend, marks: [...trend.marks, { t: Date.parse(anomaly.ts), v: anomaly.value }] };
      }
      return { ...state, alarms, trend };
    }

    case "trendLoaded": {
      const points = action.readings.map((r) => ({ t: Date.parse(r.ts), v: r.value }));
      const firstT = points[0]?.t ?? Number.POSITIVE_INFINITY;
      const marks = action.anomalies
        .filter((a) => a.metric === action.metric && Date.parse(a.ts) >= firstT)
        .map((a) => ({ t: Date.parse(a.ts), v: a.value }));
      return { ...state, trend: { deviceId: action.deviceId, metric: action.metric, points, marks } };
    }
  }
}

// ---------------------------------------------------------------- derived views

export type Condition = "alarm" | "caution" | "normal" | "offline";

export const priorityOf = (score: number): "alarm" | "caution" => (score >= ALARM_SCORE ? "alarm" : "caution");

/** ISA-101 style: a device shows its worst active alarm; otherwise offline or normal. */
export function conditionOf(row: DeviceRow, alarms: Anomaly[], now: number): Condition {
  let worst: Condition | null = null;
  for (const a of alarms) {
    if (a.device_id !== row.id || now - Date.parse(a.ts) > ALARM_HOLD_MS) continue;
    if (priorityOf(a.score) === "alarm") return "alarm";
    worst = "caution";
  }
  return worst ?? (row.online ? "normal" : "offline");
}

const RANK: Record<Condition, number> = { alarm: 0, caution: 1, offline: 2, normal: 3 };

/** Rows needing attention first, then by id, so the eye lands on trouble. */
export function sortRows(rows: DeviceRow[], alarms: Anomaly[], now: number): Array<DeviceRow & { condition: Condition }> {
  return rows
    .map((row) => ({ ...row, condition: conditionOf(row, alarms, now) }))
    .sort((a, b) => RANK[a.condition] - RANK[b.condition] || a.id.localeCompare(b.id));
}

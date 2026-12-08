import { describe, expect, it } from "vitest";
import type { Anomaly, Device } from "../api/types";
import {
  ALARM_HOLD_MS,
  ALARM_SCORE,
  SPARKLINE_POINTS,
  conditionOf,
  fleetReducer,
  initialFleet,
  sortRows,
  type FleetState,
} from "./fleet";

const T0 = Date.parse("2026-12-01T12:00:00Z");
const iso = (ms: number) => new Date(ms).toISOString();
const device = (id: string, online = true): Device => ({ id, online, created_at: iso(T0), last_seen: iso(T0) });
const anomaly = (id: number, deviceId: string, score: number, at = T0, metric = "temperature"): Anomaly => ({
  id,
  device_id: deviceId,
  metric,
  value: 40,
  score,
  ts: iso(at),
});

function loaded(...devices: Device[]): FleetState {
  return fleetReducer(initialFleet, { type: "loaded", devices, readings: {}, alarms: [] });
}

describe("telemetry", () => {
  it("updates latest values and keeps sparklines bounded", () => {
    let state = loaded(device("s1"));
    for (let i = 0; i < SPARKLINE_POINTS + 5; i++) {
      state = fleetReducer(state, {
        type: "telemetry",
        event: { type: "telemetry", device_id: "s1", ts: iso(T0 + i * 1000), metrics: { temperature: i } },
      });
    }
    const row = state.devices.s1!;
    expect(row.latest.temperature).toBe(SPARKLINE_POINTS + 4);
    expect(row.history.temperature).toHaveLength(SPARKLINE_POINTS);
  });

  it("adds a device it has not seen and marks it online", () => {
    const state = fleetReducer(loaded(), {
      type: "telemetry",
      event: { type: "telemetry", device_id: "new", ts: iso(T0), metrics: { power: 90 } },
    });
    expect(state.devices.new).toMatchObject({ online: true, latest: { power: 90 } });
  });

  it("extends the trend only for the selected device and metric", () => {
    let state = fleetReducer(loaded(device("s1"), device("s2")), {
      type: "trendLoaded",
      deviceId: "s1",
      metric: "humidity",
      readings: [{ metric: "humidity", value: 40, ts: iso(T0) }],
      anomalies: [],
    });
    state = fleetReducer(state, {
      type: "telemetry",
      event: { type: "telemetry", device_id: "s2", ts: iso(T0 + 1000), metrics: { humidity: 50 } },
    });
    state = fleetReducer(state, {
      type: "telemetry",
      event: { type: "telemetry", device_id: "s1", ts: iso(T0 + 2000), metrics: { temperature: 21 } },
    });
    expect(state.trend?.points).toHaveLength(1);
    state = fleetReducer(state, {
      type: "telemetry",
      event: { type: "telemetry", device_id: "s1", ts: iso(T0 + 3000), metrics: { humidity: 41 } },
    });
    expect(state.trend?.points.map((p) => p.v)).toEqual([40, 41]);
  });
});

describe("anomalies", () => {
  it("are listed newest first, once each, and marked on the matching trend", () => {
    let state = fleetReducer(loaded(device("s1")), {
      type: "trendLoaded",
      deviceId: "s1",
      metric: "temperature",
      readings: [{ metric: "temperature", value: 22, ts: iso(T0) }],
      anomalies: [],
    });
    state = fleetReducer(state, { type: "anomaly", anomaly: anomaly(1, "s1", 5, T0 + 1000) });
    state = fleetReducer(state, { type: "anomaly", anomaly: anomaly(2, "s1", 9, T0 + 2000, "power") });
    state = fleetReducer(state, { type: "anomaly", anomaly: anomaly(2, "s1", 9, T0 + 2000, "power") });
    expect(state.alarms.map((a) => a.id)).toEqual([2, 1]);
    expect(state.trend?.marks).toHaveLength(1);
  });
});

describe("condition", () => {
  const row = loaded(device("s1")).devices.s1!;

  it("is the worst active alarm, then offline, then normal", () => {
    expect(conditionOf(row, [], T0)).toBe("normal");
    expect(conditionOf({ ...row, online: false }, [], T0)).toBe("offline");
    expect(conditionOf(row, [anomaly(1, "s1", ALARM_SCORE - 1)], T0)).toBe("caution");
    expect(conditionOf(row, [anomaly(1, "s1", ALARM_SCORE - 1), anomaly(2, "s1", ALARM_SCORE)], T0)).toBe("alarm");
  });

  it("clears once the alarm is older than the hold time", () => {
    expect(conditionOf(row, [anomaly(1, "s1", 20)], T0 + ALARM_HOLD_MS + 1)).toBe("normal");
  });

  it("sorts rows needing attention first", () => {
    const state = loaded(device("a"), device("b", false), device("c"));
    const order = sortRows(Object.values(state.devices), [anomaly(1, "c", 20)], T0).map((r) => r.id);
    expect(order).toEqual(["c", "b", "a"]);
  });
});

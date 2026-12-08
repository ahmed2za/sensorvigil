import { useCallback, useEffect, useMemo, useReducer, useState } from "react";
import { api } from "./api/client";
import { METRICS, type LiveEvent, type Metric, type Reading } from "./api/types";
import { useLiveFeed, type ConnectionState } from "./api/useLiveFeed";
import { AlarmList } from "./components/AlarmList";
import { DeviceTable } from "./components/DeviceTable";
import { TrendChart } from "./components/TrendChart";
import { METRIC_LABEL, UNIT } from "./format";
import { MAX_ALARMS, SPARKLINE_POINTS, TREND_POINTS, fleetReducer, initialFleet, sortRows } from "./state/fleet";

const STATUS_REFRESH_MS = 10_000;
const CLOCK_TICK_MS = 5_000;

type Load = { phase: "loading" } | { phase: "ready" } | { phase: "failed"; message: string };

const CONNECTION_LABEL: Record<ConnectionState, string> = {
  connecting: "Connecting",
  live: "Live",
  offline: "Reconnecting",
};

function useNow(intervalMs: number): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), intervalMs);
    return () => clearInterval(id);
  }, [intervalMs]);
  return now;
}

export function App() {
  const [fleet, dispatch] = useReducer(fleetReducer, initialFleet);
  const [load, setLoad] = useState<Load>({ phase: "loading" });
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [metric, setMetric] = useState<Metric>("temperature");
  const now = useNow(CLOCK_TICK_MS);

  const onEvent = useCallback((event: LiveEvent) => {
    if (event.type === "telemetry") dispatch({ type: "telemetry", event });
    else dispatch({ type: "anomaly", anomaly: event });
  }, []);
  const connection = useLiveFeed(onEvent);

  const loadFleet = useCallback(async (signal?: AbortSignal) => {
    setLoad({ phase: "loading" });
    try {
      const [devices, alarms] = await Promise.all([api.devices(signal), api.anomalies({ limit: MAX_ALARMS }, signal)]);
      const histories = await Promise.all(
        devices.map((d) => api.readings(d.id, { limit: SPARKLINE_POINTS * METRICS.length }, signal)),
      );
      const readings: Record<string, Reading[]> = {};
      devices.forEach((d, i) => (readings[d.id] = histories[i] ?? []));
      dispatch({ type: "loaded", devices, readings, alarms });
      setSelectedId((current) => current ?? alarms[0]?.device_id ?? devices[0]?.id ?? null);
      setLoad({ phase: "ready" });
    } catch (error) {
      if (signal?.aborted) return;
      setLoad({ phase: "failed", message: error instanceof Error ? error.message : String(error) });
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadFleet(controller.signal);
    return () => controller.abort();
  }, [loadFleet]);

  // Online/offline comes from last_seen on the server; refresh it in the background.
  useEffect(() => {
    const id = setInterval(() => {
      api.devices().then((devices) => dispatch({ type: "statusRefreshed", devices }), () => undefined);
    }, STATUS_REFRESH_MS);
    return () => clearInterval(id);
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    const controller = new AbortController();
    Promise.all([
      api.readings(selectedId, { metric, limit: TREND_POINTS }, controller.signal),
      api.anomalies({ deviceId: selectedId, limit: 200 }, controller.signal),
    ]).then(
      ([readings, anomalies]) => dispatch({ type: "trendLoaded", deviceId: selectedId, metric, readings, anomalies }),
      () => undefined, // aborted or failed: the previous trend stays until the next selection
    );
    return () => controller.abort();
  }, [selectedId, metric]);

  const rows = useMemo(() => sortRows(Object.values(fleet.devices), fleet.alarms, now), [fleet.devices, fleet.alarms, now]);
  const inAlarm = rows.filter((r) => r.condition === "alarm" || r.condition === "caution").length;
  const online = rows.filter((r) => r.condition !== "offline").length;
  const trend = fleet.trend?.deviceId === selectedId && fleet.trend.metric === metric ? fleet.trend : null;

  const selectFromAlarm = (deviceId: string, m: Metric) => {
    setSelectedId(deviceId);
    setMetric(m);
  };

  return (
    <div className="shell">
      <header className="topbar">
        <div className="brand">
          <svg viewBox="0 0 16 16" aria-hidden="true">
            <path d="M1 9h3.2l2-5.5 2.4 9 2.1-3.5H15" />
          </svg>
          <h1>SensorVigil</h1>
          <span className="brand__sub">Fleet monitor</span>
        </div>
        <dl className="summary">
          <div>
            <dt>Devices</dt>
            <dd>{rows.length}</dd>
          </div>
          <div>
            <dt>Online</dt>
            <dd>{online}</dd>
          </div>
          <div className={inAlarm ? "summary--alarm" : ""}>
            <dt>Needing attention</dt>
            <dd>{inAlarm}</dd>
          </div>
        </dl>
        <p className={`connection connection--${connection}`} role="status">
          <span aria-hidden="true" className="connection__dot" />
          {CONNECTION_LABEL[connection]}
        </p>
      </header>

      <main className="layout">
        <section className="panel panel--devices" aria-labelledby="devices-title">
          <h2 id="devices-title">Devices</h2>
          {load.phase === "loading" && rows.length === 0 && <p className="empty">Loading fleet…</p>}
          {load.phase === "failed" && (
            <div className="notice" role="alert">
              <p>Could not reach the backend ({load.message}).</p>
              <button type="button" className="button" onClick={() => void loadFleet()}>
                Try again
              </button>
            </div>
          )}
          {load.phase === "ready" && rows.length === 0 && (
            <p className="empty">
              No devices registered yet. Register one with <code>POST /api/devices</code> or start the simulator.
            </p>
          )}
          {rows.length > 0 && (
            <DeviceTable
              rows={rows}
              alarms={fleet.alarms}
              now={now}
              metric={metric}
              selectedId={selectedId}
              onSelect={setSelectedId}
            />
          )}
        </section>

        <section className="panel panel--trend" aria-labelledby="trend-title">
          <div className="panel__head">
            <h2 id="trend-title">
              {selectedId ? (
                <>
                  {selectedId} <span className="muted">{METRIC_LABEL[metric]}</span>
                </>
              ) : (
                "Trend"
              )}
            </h2>
            <div className="segmented" role="group" aria-label="Metric">
              {METRICS.map((m) => (
                <button key={m} type="button" aria-pressed={m === metric} onClick={() => setMetric(m)}>
                  {METRIC_LABEL[m]}
                </button>
              ))}
            </div>
          </div>
          {selectedId ? (
            <TrendChart
              points={trend?.points ?? []}
              marks={trend?.marks ?? []}
              unit={UNIT[metric] ?? ""}
              label={`${METRIC_LABEL[metric]} of ${selectedId} over time, anomalies marked`}
            />
          ) : (
            <p className="empty">Select a device to see its trend.</p>
          )}
        </section>

        <section className="panel panel--alarms" aria-labelledby="alarms-title">
          <h2 id="alarms-title">Anomalies</h2>
          <AlarmList alarms={fleet.alarms} now={now} onSelect={selectFromAlarm} />
        </section>
      </main>
    </div>
  );
}

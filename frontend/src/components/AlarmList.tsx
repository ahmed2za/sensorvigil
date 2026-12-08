import type { Anomaly, Metric } from "../api/types";
import { METRICS } from "../api/types";
import { UNIT, formatAgo, formatValue } from "../format";
import { ALARM_HOLD_MS, priorityOf } from "../state/fleet";
import { StatusMark } from "./StatusMark";

interface Props {
  alarms: Anomaly[];
  now: number;
  onSelect: (deviceId: string, metric: Metric) => void;
}

const asMetric = (name: string): Metric | null => (METRICS as readonly string[]).includes(name) ? (name as Metric) : null;

export function AlarmList({ alarms, now, onSelect }: Props) {
  if (alarms.length === 0) {
    return <p className="empty">No anomalies yet. Readings outside a device's normal band will appear here.</p>;
  }
  return (
    <ol className="alarms">
      {alarms.map((a) => {
        const at = Date.parse(a.ts);
        const active = now - at <= ALARM_HOLD_MS;
        const metric = asMetric(a.metric);
        return (
          <li key={a.id} className={`alarm${active ? "" : " alarm--cleared"}`}>
            <button type="button" className="alarm__body" disabled={!metric} onClick={() => metric && onSelect(a.device_id, metric)}>
              <span className="alarm__head">
                {active ? <StatusMark condition={priorityOf(a.score)} /> : <StatusMark condition="normal" label="Cleared" />}
                <time dateTime={a.ts} title={new Date(at).toLocaleString()}>
                  {formatAgo(at, now)}
                </time>
              </span>
              <span className="alarm__what">
                <strong>{a.device_id}</strong> {a.metric}{" "}
                <span className="num">
                  {formatValue(a.value, a.metric)} {UNIT[a.metric] ?? ""}
                </span>
              </span>
              <span className="alarm__why">{a.score.toFixed(1)} standard deviations from normal</span>
            </button>
          </li>
        );
      })}
    </ol>
  );
}

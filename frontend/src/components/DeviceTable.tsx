import { METRICS, type Anomaly, type Metric } from "../api/types";
import { METRIC_LABEL, UNIT, formatValue } from "../format";
import { ALARM_HOLD_MS, priorityOf, type Condition, type DeviceRow } from "../state/fleet";
import { Sparkline } from "./Sparkline";
import { StatusMark } from "./StatusMark";

interface Props {
  rows: Array<DeviceRow & { condition: Condition }>;
  alarms: Anomaly[];
  now: number;
  metric: Metric;
  selectedId: string | null;
  onSelect: (deviceId: string) => void;
}

/** Worst active priority per "device/metric", so the offending value itself is highlighted. */
function activeCells(alarms: Anomaly[], now: number): Map<string, "alarm" | "caution"> {
  const cells = new Map<string, "alarm" | "caution">();
  for (const a of alarms) {
    if (now - Date.parse(a.ts) > ALARM_HOLD_MS) continue;
    const key = `${a.device_id}/${a.metric}`;
    if (cells.get(key) !== "alarm") cells.set(key, priorityOf(a.score));
  }
  return cells;
}

export function DeviceTable({ rows, alarms, now, metric, selectedId, onSelect }: Props) {
  const cells = activeCells(alarms, now);
  return (
    <table className="devices">
      <caption className="visually-hidden">Devices, those needing attention first. Select a row to chart it.</caption>
      <thead>
        <tr>
          <th scope="col">Status</th>
          <th scope="col">Device</th>
          {METRICS.map((m) => (
            <th scope="col" key={m} className="num">
              {METRIC_LABEL[m]} <span className="unit">{UNIT[m]}</span>
            </th>
          ))}
          <th scope="col">{METRIC_LABEL[metric]}, recent</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => {
          const selected = row.id === selectedId;
          return (
            <tr
              key={row.id}
              className={`devices__row devices__row--${row.condition}${selected ? " is-selected" : ""}`}
              onClick={() => onSelect(row.id)}
            >
              <td>
                <StatusMark condition={row.condition} />
              </td>
              <th scope="row">
                {/* The click bubbles to the row; the button gives keyboard users a focus stop. */}
                <button type="button" className="devices__name" aria-pressed={selected}>
                  {row.id}
                </button>
              </th>
              {METRICS.map((m) => {
                const level = cells.get(`${row.id}/${m}`);
                return (
                  <td key={m} className={`num${level ? ` cell--${level}` : ""}`}>
                    {formatValue(row.latest[m], m)}
                  </td>
                );
              })}
              <td>
                <Sparkline values={row.history[metric]} label={`${row.id} ${METRIC_LABEL[metric]} recent trend`} />
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

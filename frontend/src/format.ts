import type { Metric } from "./api/types";

export const METRIC_LABEL: Record<Metric, string> = {
  temperature: "Temperature",
  humidity: "Humidity",
  power: "Power",
};

export const UNIT: Record<string, string> = { temperature: "°C", humidity: "%", power: "W" };

export const formatValue = (value: number | undefined, metric: string): string =>
  value === undefined ? "–" : `${value.toFixed(metric === "power" ? 0 : 1)}`;

export const formatClock = (ms: number): string =>
  new Date(ms).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });

export function formatAgo(ms: number, now: number): string {
  const seconds = Math.max(0, Math.round((now - ms) / 1000));
  if (seconds < 60) return `${seconds}s ago`;
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  return `${Math.floor(minutes / 60)} h ago`;
}

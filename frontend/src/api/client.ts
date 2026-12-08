import type { Anomaly, Device, FleetStats, Metric, Reading } from "./types";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly url: string,
  ) {
    super(`${url} answered ${status}`);
  }
}

async function getJson<T>(url: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(url, signal ? { signal } : {});
  if (!response.ok) throw new ApiError(response.status, url);
  return (await response.json()) as T;
}

const device = (id: string) => `/api/devices/${encodeURIComponent(id)}`;

export const api = {
  devices: (signal?: AbortSignal) => getJson<Device[]>("/api/devices", signal),

  readings: (deviceId: string, opts: { metric?: Metric; limit: number }, signal?: AbortSignal) => {
    const query = new URLSearchParams({ limit: String(opts.limit) });
    if (opts.metric) query.set("metric", opts.metric);
    return getJson<Reading[]>(`${device(deviceId)}/readings?${query}`, signal);
  },

  anomalies: (opts: { deviceId?: string; limit: number }, signal?: AbortSignal) => {
    const query = new URLSearchParams({ limit: String(opts.limit) });
    if (opts.deviceId) query.set("device_id", opts.deviceId);
    return getJson<Anomaly[]>(`/api/anomalies?${query}`, signal);
  },

  stats: (signal?: AbortSignal) => getJson<FleetStats>("/api/stats", signal),
};

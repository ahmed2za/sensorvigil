import { useLayoutEffect, useRef, useState } from "react";
import { formatClock } from "../format";
import type { Point } from "../state/fleet";

const HEIGHT = 300;
const PAD = { top: 24, right: 16, bottom: 28, left: 48 };
/** Mirrors the backend detector so the band shows what "normal" means to it. */
const BAND_WINDOW = 60;
const BAND_SIGMA = 3.5;
/** A silence longer than this breaks the trace instead of drawing a straight line across it. */
const GAP_MS = 60_000;

interface Props {
  points: Point[];
  marks: Point[];
  unit: string;
  label: string;
}

function niceTicks(min: number, max: number, count: number): number[] {
  const raw = (max - min) / count || 1;
  const magnitude = 10 ** Math.floor(Math.log10(raw));
  const step = ([1, 2, 2.5, 5, 10].find((f) => f * magnitude >= raw) ?? 10) * magnitude;
  const ticks: number[] = [];
  for (let v = Math.ceil(min / step) * step; v <= max + 1e-9; v += step) ticks.push(Number(v.toFixed(6)));
  return ticks;
}

/** Mean ± 3.5σ of the latest normal readings, as the rolling z-score detector sees them. */
export function normalBand(points: Point[], marks: Point[]): { low: number; high: number } | null {
  const flagged = new Set(marks.map((m) => m.t));
  const normal = points.filter((p) => !flagged.has(p.t)).slice(-BAND_WINDOW);
  if (normal.length < 20) return null;
  const mean = normal.reduce((s, p) => s + p.v, 0) / normal.length;
  const sd = Math.sqrt(normal.reduce((s, p) => s + (p.v - mean) ** 2, 0) / (normal.length - 1));
  return { low: mean - BAND_SIGMA * sd, high: mean + BAND_SIGMA * sd };
}

function useWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [width, setWidth] = useState(0);
  useLayoutEffect(() => {
    const element = ref.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => setWidth(entry?.contentRect.width ?? 0));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  return [ref, width] as const;
}

export function TrendChart({ points, marks, unit, label }: Props) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const first = points[0];
  const last = points.at(-1);

  if (!first || !last || points.length < 2) {
    return (
      <div ref={ref} className="chart chart--empty" style={{ height: HEIGHT }}>
        <p className="empty">Waiting for readings…</p>
      </div>
    );
  }

  const band = normalBand(points, marks);
  const values = [...points, ...marks].map((p) => p.v).concat(band ? [band.low, band.high] : []);
  const pad = (Math.max(...values) - Math.min(...values)) * 0.08 || 1;
  const yMin = Math.min(...values) - pad;
  const yMax = Math.max(...values) + pad;
  const tSpan = last.t - first.t || 1;

  const plotW = Math.max(width - PAD.left - PAD.right, 10);
  const plotH = HEIGHT - PAD.top - PAD.bottom;
  const x = (t: number) => PAD.left + ((t - first.t) / tSpan) * plotW;
  const y = (v: number) => PAD.top + (1 - (v - yMin) / (yMax - yMin)) * plotH;
  const line = points
    .map((p, i) => {
      const joined = i > 0 && p.t - (points[i - 1]?.t ?? p.t) <= GAP_MS;
      return `${joined ? "L" : "M"}${x(p.t).toFixed(1)} ${y(p.v).toFixed(1)}`;
    })
    .join("");
  const timeTicks = Array.from({ length: 5 }, (_, i) => first.t + (tSpan * i) / 4);

  return (
    <div ref={ref} className="chart">
      {width > 0 && (
        <svg width={width} height={HEIGHT} role="img" aria-label={label}>
          {band && (
            <g className="chart__band">
              <rect x={PAD.left} y={y(band.high)} width={plotW} height={Math.max(y(band.low) - y(band.high), 0)} />
              <text x={PAD.left + plotW - 6} y={y(band.high) + 13} textAnchor="end">
                normal band ±{BAND_SIGMA}σ
              </text>
            </g>
          )}
          <g className="chart__grid">
            {niceTicks(yMin, yMax, 5).map((v) => (
              <g key={v}>
                <line x1={PAD.left} x2={PAD.left + plotW} y1={y(v)} y2={y(v)} />
                <text x={PAD.left - 8} y={y(v)} dy="0.32em" textAnchor="end">
                  {v}
                </text>
              </g>
            ))}
            {timeTicks.map((t, i) => (
              <text key={t} x={x(t)} y={HEIGHT - 8} textAnchor={i === 0 ? "start" : i === 4 ? "end" : "middle"}>
                {formatClock(t)}
              </text>
            ))}
            <text x={PAD.left - 8} y={12} textAnchor="end" className="chart__unit">
              {unit}
            </text>
          </g>
          <path className="chart__trace" d={line} />
          <g className="chart__marks">
            {marks.map((m) => (
              <rect key={m.t} x={x(m.t) - 4} y={y(m.v) - 4} width={8} height={8}>
                <title>{`Anomaly ${m.v} ${unit} at ${formatClock(m.t)}`}</title>
              </rect>
            ))}
          </g>
        </svg>
      )}
    </div>
  );
}

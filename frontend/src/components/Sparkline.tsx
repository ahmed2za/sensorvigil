const WIDTH = 96;
const HEIGHT = 22;

/** A tiny trend line. Scaled to its own range: it shows shape, not magnitude. */
export function Sparkline({ values, label }: { values: number[]; label: string }) {
  if (values.length < 2) return <span className="sparkline sparkline--empty" aria-hidden="true" />;
  const min = Math.min(...values);
  const span = Math.max(...values) - min || 1;
  const step = WIDTH / (values.length - 1);
  const d = values
    .map((v, i) => `${i ? "L" : "M"}${(i * step).toFixed(1)} ${(HEIGHT - 2 - ((v - min) / span) * (HEIGHT - 4)).toFixed(1)}`)
    .join("");
  return (
    <svg className="sparkline" viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label={label}>
      <path d={d} />
    </svg>
  );
}

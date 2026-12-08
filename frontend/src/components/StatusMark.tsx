import type { Condition } from "../state/fleet";

const LABEL: Record<Condition, string> = {
  alarm: "Alarm",
  caution: "Caution",
  offline: "Offline",
  normal: "Normal",
};

/** Shape + word, so the state survives colour blindness and greyscale printing. */
export function StatusMark({ condition, label }: { condition: Condition; label?: string }) {
  return (
    <span className={`status status--${condition}`}>
      <svg className="status__shape" viewBox="0 0 10 10" aria-hidden="true">
        {condition === "alarm" && <rect x="1" y="1" width="8" height="8" />}
        {condition === "caution" && <path d="M5 0.8 9.4 9H0.6Z" />}
        {condition === "offline" && <circle cx="5" cy="5" r="3.6" />}
        {condition === "normal" && <rect x="2" y="4.25" width="6" height="1.5" />}
      </svg>
      {label ?? LABEL[condition]}
    </span>
  );
}

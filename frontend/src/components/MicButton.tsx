"use client";

import type { MicState } from "@/lib/voice";
import styles from "./MicButton.module.css";

interface Props {
  state: MicState;
  level: number;
  onStart: () => void;
  onStop: () => void;
  size?: "large" | "small";
  disabled?: boolean;
}

const LABEL: Record<MicState, string> = {
  idle: "Tap and speak",
  requesting: "Starting mic…",
  listening: "Listening… tap to stop",
  processing: "Understanding…",
};

export function MicButton({ state, level, onStart, onStop, size = "large", disabled }: Props) {
  const active = state === "listening";
  const busy = state === "processing" || state === "requesting";
  const scale = 1 + level * 0.5;
  return (
    <div className={`${styles.wrap} ${styles[size]}`}>
      <button
        type="button"
        className={`${styles.mic} ${active ? styles.live : ""} ${busy ? styles.busy : ""}`}
        onClick={active ? onStop : onStart}
        disabled={disabled || busy}
        aria-label={active ? "Stop listening" : "Speak your payments"}
        aria-pressed={active}
      >
        {active ? <span className={styles.ring} style={{ transform: `scale(${scale})` }} aria-hidden /> : null}
        {active ? <span className={styles.ring2} style={{ transform: `scale(${1 + level * 0.9})` }} aria-hidden /> : null}
        <span className={styles.icon} aria-hidden>
          {busy ? <span className={styles.spinner} /> : "🎙️"}
        </span>
      </button>
      {size === "large" ? (
        <span className={styles.label} aria-live="polite">
          {LABEL[state]}
        </span>
      ) : null}
      {active && size === "large" ? (
        <span className={styles.bars} aria-hidden>
          {Array.from({ length: 9 }, (_, i) => (
            <i key={i} style={{ height: `${8 + level * 46 * (1 - Math.abs(i - 4) / 6) * (0.7 + ((i * 37) % 10) / 30)}px` }} />
          ))}
        </span>
      ) : null}
    </div>
  );
}

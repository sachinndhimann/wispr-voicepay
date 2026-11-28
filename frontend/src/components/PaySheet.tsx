"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { CATEGORY_ICONS, rupees } from "@/lib/format";
import type { Task } from "@/lib/types";
import styles from "./PaySheet.module.css";

type Step = "review" | "upi" | "checking" | "paid" | "failed" | "pending";

interface Props {
  task: Task;
  onClose: () => void;
  onDone: (task: Task) => void;
}

function initialStep(t: Task): Step {
  if (t.status === "HANDOFF") return "upi";
  if (t.status === "PENDING") return "pending";
  return "review";
}

/**
 * Review → hand off to a UPI app → wait for the adapter's answer.
 * With the mock adapter the "UPI app" is a clearly labelled simulation inside this sheet.
 */
export function PaySheet({ task: initial, onClose, onDone }: Props) {
  const [task, setTask] = useState(initial);
  const [step, setStep] = useState<Step>(initialStep(initial));
  const [upiUrl, setUpiUrl] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && !busy && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, busy]);

  async function act<T>(fn: () => Promise<T>): Promise<T | null> {
    setBusy(true);
    setError(null);
    try {
      return await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
      return null;
    } finally {
      setBusy(false);
    }
  }

  async function confirm() {
    const h = await act(async () => {
      if (task.status !== "REVIEW") await api.review(task.id);
      return api.handoff(task.id);
    });
    if (!h) return;
    setTask(h.task);
    setUpiUrl(h.upi_url);
    if (h.simulated) setStep("upi");
    else {
      window.location.href = h.upi_url; // a real UPI app takes over; we check status on return
      setStep("pending");
    }
  }

  async function simulate(outcome: "success" | "failure") {
    setStep("checking");
    const [t] = await Promise.all([act(() => api.simulate(task.id, outcome)), new Promise((r) => setTimeout(r, 1400))]);
    if (!t) return setStep("upi");
    setTask(t);
    setStep(t.status === "VERIFIED_PAID" ? "paid" : "failed");
    onDone(t);
  }

  const icon = CATEGORY_ICONS[task.category] ?? "🧾";

  return (
    <div className="overlay" role="presentation" onClick={(e) => e.target === e.currentTarget && !busy && step === "review" && onClose()}>
      <div className={`sheet ${styles.sheet}`} role="dialog" aria-modal="true" aria-labelledby="pay-title">
        {step === "review" ? (
          <>
            <h2 id="pay-title">Check before you pay</h2>
            <div className={styles.payee}>
              <span className={styles.icon} aria-hidden>
                {icon}
              </span>
              <div>
                <p className={styles.name}>{task.recipient_name}</p>
                <p className="upi">{task.upi_id}</p>
              </div>
            </div>
            <p className={styles.amount}>{rupees(task.amount)}</p>
            {task.purpose ? <p className={styles.purpose}>for {task.purpose}</p> : null}
            <ul className={styles.safety}>
              <li>Your UPI app opens next. You enter your PIN there, not here.</li>
              <li>VoicePay never asks for your UPI PIN or OTP.</li>
            </ul>
            {error ? <p className="form-error" role="alert">{error}</p> : null}
            <div className="sheet-actions">
              <button type="button" className="btn btn-ghost" onClick={onClose} disabled={busy}>
                Not now
              </button>
              <button type="button" className="btn btn-primary" onClick={confirm} disabled={busy}>
                {busy ? "Opening…" : "Confirm and open UPI app"}
              </button>
            </div>
          </>
        ) : null}

        {step === "upi" ? (
          <div className={styles.upiApp}>
            <p className={styles.simBadge}>SIMULATED UPI APP · DEMO MODE</p>
            <h2 id="pay-title" className={styles.upiTitle}>
              Paying {task.recipient_name}
            </h2>
            <p className="upi">{task.upi_id}</p>
            <p className={styles.upiAmount}>{rupees(task.amount)}</p>
            <p className={styles.upiNote}>
              In a real UPI app you would enter your PIN here. This demo has no PIN and moves no money.
            </p>
            {upiUrl ? <p className={styles.intent}>{upiUrl}</p> : null}
            {error ? <p className="form-error" role="alert">{error}</p> : null}
            <button type="button" className={`btn btn-large ${styles.upiPay}`} onClick={() => simulate("success")} disabled={busy}>
              Simulate successful payment
            </button>
            <button type="button" className="btn btn-ghost" onClick={() => simulate("failure")} disabled={busy}>
              Simulate a failure
            </button>
          </div>
        ) : null}

        {step === "checking" ? (
          <div className={styles.center} role="status" aria-live="polite">
            <span className={styles.spinner} aria-hidden />
            <h2 id="pay-title">Checking payment status…</h2>
            <p className="muted">VoicePay marks a payment paid only when the payment service confirms it.</p>
          </div>
        ) : null}

        {step === "paid" ? (
          <div className={styles.center} role="status" aria-live="polite">
            <span className={styles.tick} aria-hidden>
              ✓
            </span>
            <h2 id="pay-title">Payment successful</h2>
            <p className={styles.paidLine}>
              {rupees(task.amount)} to {task.recipient_name}
            </p>
            <p className={`chip chip-mock ${styles.simChip}`}>Simulated · no money moved</p>
            <button type="button" className="btn btn-primary btn-large" onClick={onClose}>
              Done
            </button>
          </div>
        ) : null}

        {step === "failed" ? (
          <div className={styles.center} role="status" aria-live="polite">
            <span className={`${styles.tick} ${styles.cross}`} aria-hidden>
              ✕
            </span>
            <h2 id="pay-title">Payment didn’t go through</h2>
            <p className="muted">It is saved under Failed. You can edit it and try again.</p>
            <button type="button" className="btn btn-secondary btn-large" onClick={onClose}>
              Close
            </button>
          </div>
        ) : null}

        {step === "pending" ? (
          <div className={styles.center}>
            <h2 id="pay-title">Waiting for confirmation</h2>
            <p className="muted">This payment was opened in a UPI app. Check that app; VoicePay will not mark it paid without confirmation.</p>
            <button type="button" className="btn btn-secondary btn-large" onClick={onClose}>
              Close
            </button>
          </div>
        ) : null}
      </div>
    </div>
  );
}

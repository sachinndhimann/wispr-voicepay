"use client";

import { useEffect, useRef, useState } from "react";
import { rupees } from "@/lib/format";
import type { Task } from "@/lib/types";

interface Props {
  task: Task;
  onClose: () => void;
  onConfirm: (reason: string) => Promise<void>;
}

export function CancelDialog({ task, onClose, onConfirm }: Props) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const keepBtn = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    keepBtn.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="overlay" onClick={onClose}>
      <div
        className="sheet sheet-small"
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="cancel-title"
        onClick={(e) => e.stopPropagation()}
      >
        <h2 id="cancel-title">Cancel this payment?</h2>
        <p className="confirm-line">
          <strong>{rupees(task.amount)}</strong> to <strong>{task.recipient_name || "recipient not set"}</strong>
          {task.purpose ? ` for ${task.purpose}` : ""}
        </p>
        <p className="muted">It moves to Cancelled. You can restore it later.</p>
        <label>
          Reason <span className="optional">optional</span>
          <input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Paid in cash" />
        </label>
        {error ? (
          <p className="form-error" role="alert">
            {error}
          </p>
        ) : null}
        <div className="sheet-actions">
          <button ref={keepBtn} className="btn btn-secondary" onClick={onClose}>
            Keep it
          </button>
          <button
            className="btn btn-danger"
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              try {
                await onConfirm(reason);
              } catch (err) {
                setError(err instanceof Error ? err.message : "Could not cancel");
                setBusy(false);
              }
            }}
          >
            {busy ? "Cancelling…" : "Yes, cancel"}
          </button>
        </div>
      </div>
    </div>
  );
}

"use client";

import { useEffect, useState } from "react";
import { CATEGORY_ICONS } from "@/lib/format";
import { draftHint, type DraftTask } from "@/lib/parse";
import type { Contact } from "@/lib/types";
import styles from "./ParseSheet.module.css";

interface Props {
  draft: DraftTask;
  index: number;
  contacts: Contact[];
  highlighted: boolean;
  onEdit: (d: DraftTask, revalidate: boolean) => void;
  onPick: (d: DraftTask, contactId: number) => void;
  onRemove: (d: DraftTask) => void;
}

export function DraftCard({ draft, index, contacts, highlighted, onEdit, onPick, onRemove }: Props) {
  const [amount, setAmount] = useState(draft.amount != null ? String(draft.amount) : "");
  const [name, setName] = useState(draft.recipient_name ?? "");
  const [amountError, setAmountError] = useState<string | null>(null);

  // Keep local inputs in sync when a spoken correction changes the draft.
  useEffect(() => setAmount(draft.amount != null ? String(draft.amount) : ""), [draft.amount]);
  useEffect(() => setName(draft.recipient_name ?? ""), [draft.recipient_name]);

  const hint = draftHint(draft);
  const label = `Payment ${index + 1}`;
  const choosing = draft.contact_id == null && draft.candidates.length > 0;

  function commitAmount() {
    const raw = amount.replace(/[₹,\s]/g, "");
    if (raw === "") {
      if (draft.amount !== null) onEdit({ ...draft, amount: null }, true);
      setAmountError(null);
      return;
    }
    const n = Number(raw);
    if (!Number.isFinite(n) || n <= 0) {
      setAmountError("Enter an amount greater than zero");
      return;
    }
    setAmountError(null);
    const rounded = Math.round(n * 100) / 100;
    if (rounded !== draft.amount) onEdit({ ...draft, amount: rounded }, true);
  }

  function commitName() {
    const v = name.trim() || null;
    if (v === draft.recipient_name) return;
    // A typed name unlinks the old contact; the server re-matches it.
    onEdit({ ...draft, recipient_name: v, contact_id: null, upi_id: null, candidates: [] }, true);
  }

  return (
    <article
      className={`card tone-${hint.tone === "ok" ? "ok" : hint.tone === "info" ? "info" : "warn"} ${styles.draft} ${highlighted ? styles.flash : ""}`}
      aria-label={label}
    >
      <div className={styles.draftHead}>
        <span className="card-icon" aria-hidden>
          {CATEGORY_ICONS[draft.category] ?? "🧾"}
        </span>
        <span className={`chip chip-${hint.tone}`}>{hint.text}</span>
        <button type="button" className={`btn btn-ghost ${styles.remove}`} onClick={() => onRemove(draft)} aria-label={`Remove ${label}`}>
          Remove
        </button>
      </div>

      <div className={styles.fields}>
        <label className={styles.field}>
          <span>To</span>
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            onBlur={commitName}
            onKeyDown={(e) => e.key === "Enter" && (e.currentTarget as HTMLInputElement).blur()}
            placeholder="Who to pay"
            aria-describedby={`${draft.draft_id}-upi`}
          />
          <small id={`${draft.draft_id}-upi`} className={styles.sub}>
            {draft.upi_id ? <span className="upi">{draft.upi_id}</span> : draft.contact_id ? "No UPI ID saved" : null}
            {draft.spoken_recipient && draft.spoken_recipient !== draft.recipient_name ? (
              <span> · you said “{draft.spoken_recipient}”</span>
            ) : null}
          </small>
        </label>
        <label className={styles.field}>
          <span>Amount</span>
          <div className={styles.amountBox}>
            <span aria-hidden>₹</span>
            <input
              inputMode="decimal"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              onBlur={commitAmount}
              onKeyDown={(e) => e.key === "Enter" && (e.currentTarget as HTMLInputElement).blur()}
              placeholder="0"
              aria-invalid={amountError ? true : undefined}
            />
          </div>
          {amountError ? <small className={styles.err}>{amountError}</small> : null}
        </label>
        <label className={styles.field}>
          <span>Due</span>
          <input type="date" value={draft.due_date ?? ""} onChange={(e) => onEdit({ ...draft, due_date: e.target.value || null }, false)} />
        </label>
        <label className={`${styles.field} ${styles.wide}`}>
          <span>For</span>
          <input
            value={draft.purpose ?? ""}
            onChange={(e) => onEdit({ ...draft, purpose: e.target.value || null }, false)}
            placeholder="Purpose (optional)"
          />
        </label>
      </div>

      {choosing ? (
        <fieldset className={styles.choose}>
          <legend>
            {draft.match.status === "ambiguous"
              ? `Which ${draft.spoken_recipient ?? "contact"}?`
              : `Did you mean…`}
          </legend>
          <div className={styles.options}>
            {draft.candidates.map((c) => (
              <button key={c.contact_id} type="button" className={`btn btn-secondary ${styles.option}`} onClick={() => onPick(draft, c.contact_id)}>
                <strong>{c.name}</strong>
                <span className="upi">{c.upi_id ?? "no UPI ID"}</span>
              </button>
            ))}
          </div>
        </fieldset>
      ) : null}

      {draft.contact_id == null ? (
        <label className={`${styles.field} ${styles.link}`}>
          <span>Link to a saved contact</span>
          <select value="" onChange={(e) => e.target.value && onPick(draft, Number(e.target.value))}>
            <option value="">Choose contact…</option>
            {contacts.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
                {c.upi_id ? ` (${c.upi_id})` : ""}
              </option>
            ))}
          </select>
        </label>
      ) : null}
    </article>
  );
}

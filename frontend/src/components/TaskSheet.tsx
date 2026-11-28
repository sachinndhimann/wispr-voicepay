"use client";

import { useEffect, useRef, useState } from "react";
import { CATEGORY_LABELS, todayISO } from "@/lib/format";
import type { Category, Contact, Task, TaskCreate } from "@/lib/types";

interface Props {
  task: Task | null; // null = new task
  contacts: Contact[];
  onClose: () => void;
  onSave: (body: TaskCreate) => Promise<void>;
}

interface FormState {
  contact_id: string;
  recipient_name: string;
  upi_id: string;
  amount: string;
  purpose: string;
  category: Category;
  due_date: string;
  notes: string;
}

function initial(task: Task | null): FormState {
  return {
    contact_id: task?.contact_id ? String(task.contact_id) : "",
    recipient_name: task?.recipient_name ?? "",
    upi_id: task?.upi_id ?? "",
    amount: task?.amount != null ? String(task.amount) : "",
    purpose: task?.purpose ?? "",
    category: task?.category ?? "other",
    due_date: task ? task.due_date ?? "" : todayISO(),
    notes: task?.notes ?? "",
  };
}

export function TaskSheet({ task, contacts, onClose, onSave }: Props) {
  const [form, setForm] = useState<FormState>(() => initial(task));
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const firstField = useRef<HTMLSelectElement>(null);

  useEffect(() => {
    firstField.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const set = <K extends keyof FormState>(key: K, value: FormState[K]) => setForm((f) => ({ ...f, [key]: value }));

  function pickContact(id: string) {
    const c = contacts.find((x) => String(x.id) === id);
    setForm((f) => ({
      ...f,
      contact_id: id,
      recipient_name: c ? c.name : f.recipient_name,
      upi_id: c ? c.upi_id ?? "" : f.upi_id,
      category: c && f.category === "other" ? c.category : f.category,
    }));
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    const amount = form.amount.trim() === "" ? null : Number(form.amount);
    if (amount !== null && (!Number.isFinite(amount) || amount <= 0)) {
      setError("Enter an amount greater than zero, or leave it empty to add later.");
      return;
    }
    if (!form.recipient_name.trim() && !form.purpose.trim() && amount === null) {
      setError("Add at least who to pay, what it's for, or how much.");
      return;
    }
    setSaving(true);
    try {
      await onSave({
        contact_id: form.contact_id ? Number(form.contact_id) : null,
        recipient_name: form.recipient_name || null,
        upi_id: form.upi_id || null,
        amount,
        purpose: form.purpose || null,
        category: form.category,
        due_date: form.due_date || null,
        notes: form.notes || null,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save");
      setSaving(false);
    }
  }

  return (
    <div className="overlay" onClick={onClose}>
      <form
        className="sheet"
        role="dialog"
        aria-modal="true"
        aria-labelledby="sheet-title"
        onClick={(e) => e.stopPropagation()}
        onSubmit={submit}
      >
        <h2 id="sheet-title">{task ? "Edit payment" : "New payment"}</h2>

        <label>
          Saved contact
          <select ref={firstField} value={form.contact_id} onChange={(e) => pickContact(e.target.value)}>
            <option value="">Not a saved contact</option>
            {contacts.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
                {c.upi_id ? ` (${c.upi_id})` : " (no UPI ID)"}
              </option>
            ))}
          </select>
        </label>

        <label>
          Pay to
          <input
            value={form.recipient_name}
            onChange={(e) => set("recipient_name", e.target.value)}
            placeholder="e.g. Sabzi wala"
            autoComplete="off"
          />
        </label>

        <label>
          UPI ID <span className="optional">add later if you don't have it</span>
          <input
            value={form.upi_id}
            onChange={(e) => set("upi_id", e.target.value)}
            placeholder="name@bank"
            inputMode="email"
            autoCapitalize="none"
            autoComplete="off"
          />
        </label>

        <div className="row">
          <label>
            Amount (₹)
            <input
              value={form.amount}
              onChange={(e) => set("amount", e.target.value)}
              inputMode="decimal"
              placeholder="0"
            />
          </label>
          <label>
            Due date
            <input type="date" value={form.due_date} onChange={(e) => set("due_date", e.target.value)} />
          </label>
        </div>

        <label>
          For
          <input value={form.purpose} onChange={(e) => set("purpose", e.target.value)} placeholder="e.g. Vegetables" />
        </label>

        <label>
          Category
          <select value={form.category} onChange={(e) => set("category", e.target.value as Category)}>
            {Object.entries(CATEGORY_LABELS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>

        <label>
          Note <span className="optional">optional</span>
          <input value={form.notes} onChange={(e) => set("notes", e.target.value)} />
        </label>

        {error ? (
          <p className="form-error" role="alert">
            {error}
          </p>
        ) : null}

        <div className="sheet-actions">
          <button type="button" className="btn btn-ghost" onClick={onClose}>
            Close
          </button>
          <button type="submit" className="btn btn-primary" disabled={saving}>
            {saving ? "Saving…" : task ? "Save changes" : "Save payment"}
          </button>
        </div>
      </form>
    </div>
  );
}

"use client";

import { useCallback, useEffect, useState } from "react";
import { CancelDialog } from "@/components/CancelDialog";
import { ModeBanner } from "@/components/ModeBanner";
import { ParseSheet } from "@/components/ParseSheet";
import { PaySheet } from "@/components/PaySheet";
import { SummaryBar } from "@/components/SummaryBar";
import { TaskCard } from "@/components/TaskCard";
import { TaskSheet } from "@/components/TaskSheet";
import { api } from "@/lib/api";
import { BUCKETS, rupees } from "@/lib/format";
import type { Bucket, Contact, Health, Summary, Task, TaskCreate } from "@/lib/types";

type Sheet = { kind: "pay"; task: Task } | { kind: "speak" } | { kind: "new" } | { kind: "edit"; task: Task } | { kind: "cancel"; task: Task } | null;

export default function InboxPage() {
  const [health, setHealth] = useState<Health | null>(null);
  const [offline, setOffline] = useState<string | null>(null);
  const [bucket, setBucket] = useState<Bucket>("pending");
  const [tasks, setTasks] = useState<Task[] | null>(null);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [sheet, setSheet] = useState<Sheet>(null);
  const [toast, setToast] = useState<string | null>(null);

  const refresh = useCallback(async (b: Bucket) => {
    try {
      const [list, sum] = await Promise.all([api.tasks(b), api.summary()]);
      setTasks(list);
      setSummary(sum);
      setOffline(null);
    } catch (err) {
      setOffline(err instanceof Error ? err.message : "Can't reach VoicePay.");
    }
  }, []);

  useEffect(() => {
    api.health().then(setHealth).catch(() => setOffline("Can't reach the VoicePay backend."));
    api.contacts().then(setContacts).catch(() => undefined);
  }, []);

  useEffect(() => {
    setTasks(null);
    refresh(bucket);
  }, [bucket, refresh]);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 3500);
    return () => clearTimeout(t);
  }, [toast]);

  const closeSheet = useCallback(() => setSheet(null), []);

  async function save(body: TaskCreate) {
    if (sheet?.kind === "edit") {
      const updated = await api.update(sheet.task.id, body);
      setToast(`Updated: ${updated.recipient_name || "payment"} ${rupees(updated.amount)}`);
    } else {
      const created = await api.create(body);
      setToast(`Saved: ${created.recipient_name || "payment"} ${rupees(created.amount)}`);
    }
    setSheet(null);
    await refresh(bucket);
  }

  async function cancel(task: Task, reason: string) {
    await api.cancel(task.id, reason);
    setSheet(null);
    setToast(`Cancelled payment to ${task.recipient_name || "recipient"}`);
    await refresh(bucket);
  }

  async function restore(task: Task) {
    try {
      await api.restore(task.id);
      setToast(`Restored payment to ${task.recipient_name || "recipient"}`);
      await refresh(bucket);
    } catch (err) {
      setToast(err instanceof Error ? err.message : "Could not restore");
    }
  }

  const current = BUCKETS.find((b) => b.key === bucket)!;

  return (
    <main className="app">
      <ModeBanner health={health} error={offline} />

      <header className="header">
        <div>
          <h1>VoicePay</h1>
          <p className="tagline">Your payments, in your words</p>
        </div>
      </header>

      <SummaryBar summary={summary} />

      <nav className="tabs" role="tablist" aria-label="Payment inbox">
        {BUCKETS.map((b) => (
          <button
            key={b.key}
            role="tab"
            aria-selected={bucket === b.key}
            className={`tab ${bucket === b.key ? "active" : ""}`}
            onClick={() => setBucket(b.key)}
          >
            {b.label}
            {summary ? <span className="tab-count">{summary.counts[b.key]}</span> : null}
          </button>
        ))}
      </nav>

      <section className="list" role="tabpanel" aria-label={current.label} aria-busy={tasks === null}>
        <p className="list-hint">{current.hint}</p>
        {tasks === null && !offline ? <p className="empty">Loading…</p> : null}
        {tasks && tasks.length === 0 ? (
          <div className="empty">
            <p>Nothing here.</p>
            {bucket === "pending" ? <p className="muted">Add a payment to get started.</p> : null}
          </div>
        ) : null}
        {tasks?.map((t) => (
          <TaskCard
            key={t.id}
            task={t}
            onEdit={(task) => setSheet({ kind: "edit", task })}
            onCancel={(task) => setSheet({ kind: "cancel", task })}
            onRestore={restore}
            onPay={(task) => setSheet({ kind: "pay", task })}
          />
        ))}
      </section>

      <div className="fab-bar">
        <div className="fab-row">
          <button className="btn btn-primary btn-large" onClick={() => setSheet({ kind: "speak" })}>
            🎙️ Say payments
          </button>
          <button className="btn btn-secondary btn-large fab-secondary" onClick={() => setSheet({ kind: "new" })}>
            + Add one
          </button>
        </div>
      </div>

      {sheet?.kind === "speak" ? (
        <ParseSheet
          contacts={contacts}
          onClose={closeSheet}
          onPayRequest={async (contactId) => {
            const open = (await api.tasks()).filter(
              (t) => t.contact_id === contactId && (t.status === "READY_TO_PAY" || t.status === "REVIEW"),
            );
            if (!open.length) return false;
            setSheet({ kind: "pay", task: open[0] }); // list is sorted by due date
            return true;
          }}
          onSaved={async (saved) => {
            setSheet(null);
            setToast(saved.length === 1 ? "Saved 1 payment" : `Saved ${saved.length} payments`);
            await refresh(bucket);
          }}
        />
      ) : null}

      {sheet?.kind === "new" || sheet?.kind === "edit" ? (
        <TaskSheet
          key={sheet.kind === "edit" ? sheet.task.id : "new"}
          task={sheet.kind === "edit" ? sheet.task : null}
          contacts={contacts}
          onClose={closeSheet}
          onSave={save}
        />
      ) : null}
      {sheet?.kind === "pay" ? (
        <PaySheet
          key={sheet.task.id}
          task={sheet.task}
          onClose={() => {
            setSheet(null);
            refresh(bucket);
          }}
          onDone={() => refresh(bucket)}
        />
      ) : null}
      {sheet?.kind === "cancel" ? (
        <CancelDialog task={sheet.task} onClose={closeSheet} onConfirm={(r) => cancel(sheet.task, r)} />
      ) : null}

      {toast ? (
        <div className="toast" role="status" aria-live="polite">
          {toast}
        </div>
      ) : null}
    </main>
  );
}

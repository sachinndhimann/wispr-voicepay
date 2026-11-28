// Types and API calls for /api/parse (rule-based multi-task parsing).
import type { Category, Contact, Language, TaskCreate, TaskStatus } from "./types";

export type Locale = "en" | "hi_latn" | "hi_deva" | "pa_latn" | "pa_guru";

export interface Candidate {
  contact_id: number;
  name: string;
  upi_id: string | null;
  category: Category | null;
  score: number;
  reason: "exact" | "name" | "concept" | "fuzzy" | "picked";
}

export interface DraftTask {
  draft_id: string;
  recipient_name: string | null;
  spoken_recipient: string | null;
  contact_id: number | null;
  upi_id: string | null;
  amount: number | null;
  purpose: string | null;
  concept: string | null;
  category: Category;
  due_date: string | null;
  language: Language | null;
  source_text: string | null;
  notes: string | null;
  status: TaskStatus;
  match: { status: "resolved" | "ambiguous" | "suggested" | "none"; reason: string | null };
  candidates: Candidate[];
  issues: string[];
  needs_review: boolean;
}

export interface Clarification {
  draft_id: string | null;
  kind:
    | "choose_contact"
    | "confirm_contact"
    | "info"
    | "missing_recipient"
    | "missing_amount"
    | "check_amount"
    | "which_task"
    | "what_change";
  field: "recipient" | "amount" | null;
  question: string;
  options: unknown[];
}

export interface ParseResult {
  intent: "new_tasks" | "correction" | "select_contact" | "pay_request" | "unclear";
  language: Language;
  locale: Locale;
  tasks: DraftTask[];
  new_task_ids: string[];
  changed_task_ids: string[];
  removed_task_ids: string[];
  clarifications: Clarification[];
  unparsed: string[];
  message: string;
  pay_target?: { contact_id: number; recipient_name: string } | null;
}

async function post<T>(path: string, body: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api/parse${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      cache: "no-store",
    });
  } catch {
    throw new Error("Can't reach VoicePay right now. Your drafts are still here.");
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const j = await res.json();
      if (typeof j.detail === "string") detail = j.detail;
    } catch {
      /* not JSON */
    }
    throw new Error(detail || "Something went wrong. Your drafts are still here.");
  }
  return res.json() as Promise<T>;
}

export const parseApi = {
  parse: (text: string, existing: DraftTask[], opts: { mode?: "auto" | "new" | "correct"; stt_confidence?: number } = {}) =>
    post<ParseResult>("", { text, existing_tasks: existing, ...opts }),
  select: (task: DraftTask, contact_id: number, locale: Locale) =>
    post<{ task: DraftTask; message: string }>("/select", { task, contact_id, locale }),
  refresh: (task: DraftTask, locale: Locale) =>
    post<{ task: DraftTask; clarifications: Clarification[] }>("/refresh", { task, locale }),
};

/** Drop parser-only fields before POST /api/tasks/bulk. */
export function toTaskCreate(d: DraftTask): TaskCreate {
  return {
    recipient_name: d.recipient_name,
    contact_id: d.contact_id,
    upi_id: d.upi_id,
    amount: d.amount,
    purpose: d.purpose,
    category: d.category,
    due_date: d.due_date,
    language: d.language,
    source_text: d.source_text,
    notes: d.notes,
  };
}

/** Plain-language status for a draft card. */
export function draftHint(d: DraftTask): { tone: "ok" | "warn" | "info"; text: string } {
  if (d.issues.includes("ambiguous_recipient")) return { tone: "warn", text: "Choose who you mean" };
  if (d.issues.includes("unconfirmed_recipient")) return { tone: "warn", text: "Is this the right person?" };
  if (d.issues.includes("missing_recipient")) return { tone: "warn", text: "Who is this for?" };
  if (d.issues.includes("missing_amount")) return { tone: "warn", text: "Amount needed" };
  if (d.issues.includes("over_upi_limit")) return { tone: "warn", text: "Above usual UPI limit, please check" };
  if (d.issues.includes("unknown_recipient")) return { tone: "info", text: "Not in contacts, add UPI ID later" };
  if (d.issues.includes("missing_upi")) return { tone: "info", text: "UPI ID not saved yet" };
  if (d.needs_review) return { tone: "warn", text: "Audio was unclear, please check" };
  return { tone: "ok", text: "Ready to pay" };
}

export function contactById(contacts: Contact[], id: number | null) {
  return id == null ? undefined : contacts.find((c) => c.id === id);
}

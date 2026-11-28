import type { Bucket, Category, Task, TaskStatus } from "./types";

const inr = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", minimumFractionDigits: 0, maximumFractionDigits: 2 });

export const rupees = (n: number | null | undefined) => (n == null ? "Amount needed" : inr.format(n));

export const CATEGORY_LABELS: Record<Category, string> = {
  groceries: "Groceries",
  dairy: "Milk & dairy",
  personal_care: "Salon & care",
  utilities: "Bills",
  rent: "Rent",
  household_help: "Household help",
  transport: "Transport",
  education: "Education",
  health: "Health",
  other: "Other",
};

export const CATEGORY_ICONS: Record<Category, string> = {
  groceries: "🥬",
  dairy: "🥛",
  personal_care: "💇",
  utilities: "💡",
  rent: "🏠",
  household_help: "🧹",
  transport: "🚕",
  education: "📚",
  health: "💊",
  other: "🧾",
};

export const BUCKETS: { key: Bucket; label: string; hint: string }[] = [
  { key: "pending", label: "To pay", hint: "Due today or earlier" },
  { key: "upcoming", label: "Upcoming", hint: "Due later" },
  { key: "paid", label: "Paid", hint: "Verified payments" },
  { key: "failed", label: "Failed", hint: "Need another try" },
  { key: "cancelled", label: "Cancelled", hint: "Not paying" },
];

/** Plain-language status for people, plus a tone for colour. */
export const STATUS_INFO: Record<TaskStatus, { label: string; tone: "warn" | "ok" | "info" | "bad" | "muted" }> = {
  DRAFT: { label: "Draft", tone: "muted" },
  NEEDS_RECIPIENT: { label: "Needs UPI ID", tone: "warn" },
  NEEDS_DETAILS: { label: "Needs amount", tone: "warn" },
  READY_TO_PAY: { label: "Ready to pay", tone: "ok" },
  REVIEW: { label: "In review", tone: "info" },
  HANDOFF: { label: "Opened in UPI app", tone: "info" },
  PENDING: { label: "Waiting for confirmation", tone: "info" },
  FAILED: { label: "Failed", tone: "bad" },
  CANCELLED: { label: "Cancelled", tone: "muted" },
  VERIFIED_PAID: { label: "Paid (verified)", tone: "ok" },
};

export const EDITABLE: TaskStatus[] = ["DRAFT", "NEEDS_RECIPIENT", "NEEDS_DETAILS", "READY_TO_PAY", "REVIEW", "FAILED"];
export const CANCELLABLE: TaskStatus[] = EDITABLE;

export function todayISO(): string {
  const d = new Date();
  const off = d.getTimezoneOffset();
  return new Date(d.getTime() - off * 60000).toISOString().slice(0, 10);
}

export function dueLabel(task: Pick<Task, "due_date">): string {
  if (!task.due_date) return "No due date";
  const today = todayISO();
  const diff = Math.round((Date.parse(task.due_date) - Date.parse(today)) / 86400000);
  if (diff === 0) return "Due today";
  if (diff === 1) return "Due tomorrow";
  if (diff === -1) return "Was due yesterday";
  if (diff < 0) return `Was due ${-diff} days ago`;
  if (diff < 7) return `Due in ${diff} days`;
  return `Due ${new Date(task.due_date).toLocaleDateString("en-IN", { day: "numeric", month: "short" })}`;
}

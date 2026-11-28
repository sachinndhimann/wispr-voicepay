export type TaskStatus =
  | "DRAFT"
  | "NEEDS_RECIPIENT"
  | "NEEDS_DETAILS"
  | "READY_TO_PAY"
  | "REVIEW"
  | "HANDOFF"
  | "PENDING"
  | "FAILED"
  | "CANCELLED"
  | "VERIFIED_PAID";

export type Category =
  | "groceries"
  | "dairy"
  | "personal_care"
  | "utilities"
  | "rent"
  | "household_help"
  | "transport"
  | "education"
  | "health"
  | "other";

export type Language = "en" | "hi" | "pa" | "hinglish";

export type Bucket = "pending" | "upcoming" | "paid" | "failed" | "cancelled";

export interface TaskCreate {
  recipient_name?: string | null;
  contact_id?: number | null;
  upi_id?: string | null;
  amount?: number | null;
  purpose?: string | null;
  category?: Category;
  due_date?: string | null; // YYYY-MM-DD
  language?: Language | null;
  source_text?: string | null;
  notes?: string | null;
}

export type TaskUpdate = Omit<TaskCreate, "source_text">;

export interface Task extends Required<Omit<TaskCreate, "category">> {
  id: number;
  category: Category;
  status: TaskStatus;
  created_at: string;
  updated_at: string;
}

export interface TaskEvent {
  id: number;
  task_id: number;
  from_status: TaskStatus | null;
  to_status: TaskStatus;
  note: string | null;
  created_at: string;
}

export interface TaskDetail extends Task {
  events: TaskEvent[];
}

export interface Contact {
  id: number;
  name: string;
  aliases: string[];
  upi_id: string | null;
  category: Category;
}

export interface Summary {
  counts: Record<Bucket, number>;
  due_today_amount: number;
  open_amount: number;
  paid_this_month_amount: number;
  by_category: Partial<Record<Category, number>>;
}

export interface Health {
  status: string;
  mock_mode: boolean;
  integrations: Record<string, string>;
  version: string;
}

export interface Handoff {
  task: Task;
  upi_url: string;
  adapter: string;
  simulated: boolean;
}

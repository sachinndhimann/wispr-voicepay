import type { Bucket, Contact, Handoff, Health, Summary, Task, TaskCreate, TaskDetail, TaskUpdate } from "./types";

export class ApiError extends Error {
  constructor(message: string, public status: number) {
    super(message);
  }
}

function describe(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object" && "message" in detail) return String((detail as { message: unknown }).message);
  if (Array.isArray(detail)) {
    // FastAPI validation errors: [{loc: [...], msg: "..."}]
    return detail
      .map((d) => {
        const field = Array.isArray(d?.loc) ? d.loc[d.loc.length - 1] : "";
        const msg = String(d?.msg ?? "is invalid").replace(/^Value error, /, "");
        return field ? `${String(field).replace(/_/g, " ")}: ${msg}` : msg;
      })
      .join("; ");
  }
  return "Something went wrong";
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
      cache: "no-store",
    });
  } catch {
    throw new ApiError("Can't reach VoicePay right now. Your changes were not saved.", 0);
  }
  if (!res.ok) {
    let detail: unknown = res.statusText;
    try {
      detail = (await res.json()).detail;
    } catch {
      /* not JSON */
    }
    throw new ApiError(describe(detail), res.status);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<Health>("/health"),
  contacts: () => request<Contact[]>("/contacts"),
  summary: () => request<Summary>("/tasks/summary"),
  tasks: (bucket?: Bucket) => request<Task[]>(`/tasks${bucket ? `?bucket=${bucket}` : ""}`),
  task: (id: number) => request<TaskDetail>(`/tasks/${id}`),
  create: (body: TaskCreate) => request<Task>("/tasks", { method: "POST", body: JSON.stringify(body) }),
  createMany: (tasks: TaskCreate[]) =>
    request<Task[]>("/tasks/bulk", { method: "POST", body: JSON.stringify({ tasks }) }),
  update: (id: number, body: TaskUpdate) =>
    request<Task>(`/tasks/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  cancel: (id: number, reason?: string) =>
    request<Task>(`/tasks/${id}/cancel`, { method: "POST", body: JSON.stringify({ reason: reason || null }) }),
  restore: (id: number) => request<Task>(`/tasks/${id}/restore`, { method: "POST" }),
  review: (id: number) => request<Task>(`/tasks/${id}/review`, { method: "POST" }),
  handoff: (id: number) => request<Handoff>(`/tasks/${id}/handoff`, { method: "POST" }),
  returned: (id: number) => request<Task>(`/tasks/${id}/returned`, { method: "POST" }),
  simulate: (id: number, outcome: "success" | "failure") =>
    request<Task>(`/tasks/${id}/simulate`, { method: "POST", body: JSON.stringify({ outcome }) }),
};

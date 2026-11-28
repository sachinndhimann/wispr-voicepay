import { CANCELLABLE, CATEGORY_ICONS, CATEGORY_LABELS, EDITABLE, STATUS_INFO, dueLabel, rupees } from "@/lib/format";
import type { Task } from "@/lib/types";

interface Props {
  task: Task;
  onEdit: (t: Task) => void;
  onCancel: (t: Task) => void;
  onRestore: (t: Task) => void;
  onPay: (t: Task) => void;
}

export function TaskCard({ task, onEdit, onCancel, onRestore, onPay }: Props) {
  const status = STATUS_INFO[task.status];
  const editable = EDITABLE.includes(task.status);
  const overdue = task.due_date && dueLabel(task).startsWith("Was due") && editable;
  const title = task.recipient_name || "Recipient needed";
  // The mock payment adapter labels what it "verifies"; keep that visible on the card.
  const simulated = task.status === "VERIFIED_PAID" && (task.notes ?? "").startsWith("Simulated");

  return (
    <article className={`card tone-${status.tone}`} aria-label={`${title}, ${rupees(task.amount)}, ${status.label}`}>
      <div className="card-top">
        <span className="card-icon" aria-hidden="true">{CATEGORY_ICONS[task.category]}</span>
        <div className="card-main">
          <h3 className={task.recipient_name ? "" : "missing"}>{title}</h3>
          <p className="card-purpose">
            {task.purpose || CATEGORY_LABELS[task.category]}
            {task.upi_id ? <span className="upi"> · {task.upi_id}</span> : null}
          </p>
        </div>
        <div className={`card-amount ${task.amount == null ? "missing" : ""}`}>{rupees(task.amount)}</div>
      </div>

      <div className="card-meta">
        <span className={`chip chip-${status.tone}`}>
          {status.label}
          {simulated ? " · simulated" : ""}
        </span>
        <span className={`due ${overdue ? "overdue" : ""}`}>{dueLabel(task)}</span>
      </div>

      {task.source_text ? <p className="said">“{task.source_text}”</p> : null}
      {task.notes ? <p className="note">{task.notes}</p> : null}

      <div className="card-actions">
        {task.status === "READY_TO_PAY" || task.status === "REVIEW" ? (
          <button className="btn btn-primary" onClick={() => onPay(task)}>
            Pay {rupees(task.amount)}
          </button>
        ) : null}
        {task.status === "HANDOFF" || task.status === "PENDING" ? (
          <button className="btn btn-secondary" onClick={() => onPay(task)}>
            Check payment
          </button>
        ) : null}
        {editable ? (
          <button className="btn btn-secondary" onClick={() => onEdit(task)}>
            Edit
          </button>
        ) : null}
        {CANCELLABLE.includes(task.status) ? (
          <button className="btn btn-ghost" onClick={() => onCancel(task)}>
            Cancel payment
          </button>
        ) : null}
        {task.status === "CANCELLED" ? (
          <button className="btn btn-secondary" onClick={() => onRestore(task)}>
            Restore
          </button>
        ) : null}
      </div>
    </article>
  );
}

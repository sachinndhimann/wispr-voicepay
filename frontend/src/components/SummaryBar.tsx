import { rupees } from "@/lib/format";
import type { Summary } from "@/lib/types";

export function SummaryBar({ summary }: { summary: Summary | null }) {
  return (
    <section className="summary" aria-label="Summary">
      <div className="summary-item">
        <span className="summary-label">Due today</span>
        <span className="summary-value">{summary ? rupees(summary.due_today_amount) : "…"}</span>
      </div>
      <div className="summary-item">
        <span className="summary-label">All open</span>
        <span className="summary-value">{summary ? rupees(summary.open_amount) : "…"}</span>
      </div>
      <div className="summary-item">
        <span className="summary-label">Paid this month</span>
        <span className="summary-value">{summary ? rupees(summary.paid_this_month_amount) : "…"}</span>
      </div>
    </section>
  );
}

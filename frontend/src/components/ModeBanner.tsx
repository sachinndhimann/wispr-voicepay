import type { Health } from "@/lib/types";

export function ModeBanner({ health, error }: { health: Health | null; error: string | null }) {
  if (error) {
    return (
      <div className="banner banner-bad" role="alert">
        <strong>Offline.</strong> {error}
      </div>
    );
  }
  if (!health) return null;
  if (!health.mock_mode) return null;
  const parts = Object.entries(health.integrations)
    .filter(([, v]) => v === "mock" || v === "rules")
    .map(([k]) => k);
  return (
    <div className="banner banner-mock" role="status" aria-live="polite">
      <span className="banner-pill">DEMO MODE</span>
      <span>
        Payments are simulated. No money moves. No API keys are set
        {parts.length ? ` (${parts.join(", ")} use mock fallbacks)` : ""}.
      </span>
    </div>
  );
}

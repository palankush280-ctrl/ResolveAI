import type { TraceEvent } from "../types";

const NAMES: Record<string, string> = {
  guard: "Safety check", triage: "Understanding the request", supervisor: "Planning",
  knowledge: "Policy lookup", action: "Taking action", reply: "Writing the reply",
  qa: "Quality check", finalize: "Finished", escalate: "Handed to a human",
};

function short(v: unknown): string {
  const s = typeof v === "string" ? v : JSON.stringify(v);
  return s.length > 110 ? s.slice(0, 110) + "…" : s;
}

export default function TraceTimeline({ events }: { events: TraceEvent[] }) {
  return (
    <ol className="timeline">
      {events.map((e, i) => {
        const facts = Object.entries(e).filter(([k, v]) => k !== "node" && v !== null && v !== "" &&
          !(Array.isArray(v) && v.length === 0) && !(typeof v === "object" && !Array.isArray(v) && Object.keys(v as object).length === 0));
        return (
          <li key={i} className={e["system_error"] ? "timeline-error" : ""}>
            <p className="timeline-title">{NAMES[e.node] ?? e.node}</p>
            {facts.length > 0 && (
              <dl className="facts">
                {facts.map(([k, v]) => (<div key={k}><dt>{k.replace(/_/g, " ")}</dt><dd>{short(v)}</dd></div>))}
              </dl>
            )}
          </li>
        );
      })}
    </ol>
  );
}

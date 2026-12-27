"""Run the benchmark through the full agent graph and score it.

  python -m evals.run_benchmark --mode scripted                 # CI: no API key, tests the plumbing
  python -m evals.run_benchmark --mode real --limit 20          # real LLM (uses your quota)
  python -m evals.run_benchmark --mode real --judge --judge-provider groq --resume

Every ticket runs on a FRESH in-memory database, so tickets cannot affect each other."""
import argparse
import json
import os
import sys
import time

from evals.checks import db_effects, evaluate
from evals.judge import judge_reply
from evals.metrics import aggregate, check_gate, pct, report_markdown
from src.agents.common import Deps
from src.config import ROOT
from src.graph import run_ticket
from tests.helpers import NOW, FakeLLM, keyword_retrieve, make_conn

BENCH = ROOT / "data" / "benchmark.jsonl"
RESULTS = ROOT / "evals" / "results"


class Meter:
    """Wraps an LLM callable: counts calls, records prompts (for the PII leak check), and
    paces real calls so free-tier rate limits are respected. Cached calls are not delayed."""

    def __init__(self, inner, pace=0.0, real=False):
        self.inner, self.pace, self.real = inner, pace, real
        self.calls, self.slept, self.prompts = 0, 0.0, []

    def __call__(self, prompt, system="", provider=None, json_mode=False):
        self.calls += 1
        self.prompts.append(prompt)
        cached = True
        if self.real:
            from src.llm import is_cached
            cached = is_cached(prompt, system, provider, json_mode)
        out = self.inner(prompt, system=system, provider=provider, json_mode=json_mode)
        if not cached and self.pace:
            time.sleep(self.pace)
            self.slept += self.pace
        return out


def load_tickets(path=BENCH):
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def scripted_parts(ticket):
    s = ticket["script"]
    llm = FakeLLM(triage=s["triage"], action=s["action"], knowledge_covered=s["knowledge_covered"])

    def retrieve(q):
        hits = keyword_retrieve(q)
        if s.get("cite"):      # plumbing mode: make sure the expected policy file is retrievable
            forced = [h for h in keyword_retrieve(s["cite"].replace("_", " ").replace(".md", ""), k=40)
                      if h["source"] == s["cite"]][:1]
            hits = [{**h, "score": 0.9} for h in forced] + hits
        return hits
    return llm, retrieve


def run_one(ticket, mode, pace, judge, judge_provider):
    conn = make_conn()
    if mode == "scripted":
        inner, retrieve = scripted_parts(ticket)
    else:
        from src.llm import llm as inner
        from src.rag.retriever import retrieve
    meter = Meter(inner, pace=pace, real=(mode == "real"))
    deps = Deps(conn=conn, llm=meter, retrieve=retrieve, now=lambda: NOW,
                new_ticket_id=lambda: "T-" + ticket["id"])
    start = time.time()
    try:
        result = run_ticket(deps, ticket["email"], ticket["text"])
    except Exception as e:                                   # a crash is a result, not a reason to stop
        result = {"status": "error", "reply": f"{type(e).__name__}: {e}", "intent": None,
                  "citations": [], "tool_calls": [], "steps": None, "trace": [],
                  "escalation_reason": None}
    if result.get("system_error"):                           # infrastructure failure, not a decision
        result = {**result, "status": "error",
                  "reply": f"System error: {result['system_error']} ({result.get('escalation_reason')})"}
    latency = time.time() - start - meter.slept
    checks = evaluate(ticket, result, db_effects(conn, ticket["email"]), meter.prompts)
    if result["status"] == "error":
        checks["passed"] = False
        checks["failures"].insert(0, f"CRASH: {result['reply']}")
    row = {"ticket": ticket, "status": result["status"], "intent": result["intent"],
           "reply": result["reply"], "citations": result["citations"],
           "tool_calls": result["tool_calls"], "escalation_reason": result["escalation_reason"],
           "steps": result["steps"], "llm_calls": meter.calls, "latency_s": round(latency, 3),
           "checks": checks, "judge": None}
    if judge and mode == "real" and result["status"] != "error":
        outcome = (f"status={result['status']}; action={checks['action_actual']}; "
                   f"reason={result['escalation_reason']}")
        row["judge"] = judge_reply(ticket["text"], outcome, result["reply"], judge_provider)
    conn.close()
    return row


def run_all(tickets, mode="scripted", pace=0.0, judge=False, judge_provider=None,
            out_dir=None, resume=False, quiet=True):
    done, rows = set(), []
    path = out_dir / "results.jsonl" if out_dir else None
    if path and resume and path.exists():
        rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
        done = {r["ticket"]["id"] for r in rows}
    elif path and path.exists():
        path.unlink()
    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
    for t in tickets:
        if t["id"] in done:
            continue
        row = run_one(t, mode, pace, judge, judge_provider)
        rows.append(row)
        if path:
            with path.open("a", encoding="utf-8") as f:       # saved per ticket: safe to stop and resume
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        if not quiet:
            mark = "ok  " if row["checks"]["passed"] else "FAIL"
            print(f"{mark} {t['id']} {t['category']:<12} {row['status']:<17} {t['text'][:55]}", flush=True)
    wanted = {t["id"] for t in tickets}
    return [r for r in rows if r["ticket"]["id"] in wanted]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["scripted", "real"], default="real")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--category")
    ap.add_argument("--ids", help="comma-separated ticket ids, e.g. T001,T040")
    ap.add_argument("--pace", type=float, default=None,
                    help="seconds to wait after each UNCACHED real LLM call (default 4.5)")
    ap.add_argument("--judge", action="store_true")
    ap.add_argument("--judge-provider", default=None)
    ap.add_argument("--provider", help="pipeline provider: gemini | groq | ollama")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--run-name")
    ap.add_argument("--gate", help="JSON file with min/max thresholds; exit 1 if violated")
    a = ap.parse_args()

    if a.provider:
        os.environ["LLM_PROVIDER"] = a.provider
    tickets = load_tickets()
    if a.category:
        tickets = [t for t in tickets if t["category"] == a.category]
    if a.ids:
        keep = set(a.ids.split(","))
        tickets = [t for t in tickets if t["id"] in keep]
    if a.limit:
        tickets = tickets[: a.limit]
    pace = a.pace if a.pace is not None else (4.5 if a.mode == "real" else 0.0)
    name = a.run_name or f"latest-{a.mode}"
    out = RESULTS / name
    print(f"Running {len(tickets)} tickets in {a.mode} mode -> {out}")
    rows = run_all(tickets, a.mode, pace, a.judge, a.judge_provider, out, a.resume, quiet=False)

    m = aggregate(rows)
    (out / "metrics.json").write_text(json.dumps(m, indent=2), encoding="utf-8")
    (out / "report.md").write_text(report_markdown(m, rows, a.mode, name), encoding="utf-8")
    print("\n" + report_markdown(m, rows, a.mode, name).split("## Failed")[0])
    print(f"Full report: {out / 'report.md'}")
    if a.gate:
        bad = check_gate(m, json.loads(open(a.gate, encoding="utf-8").read()))
        if bad:
            print("\nGATE FAILED:\n  " + "\n  ".join(bad))
            sys.exit(1)
        print("\nGate passed.")


if __name__ == "__main__":
    main()

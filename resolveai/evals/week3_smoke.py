"""Runs the 30 Week 1 tickets through the full agent graph and prints a summary table.
This is a smoke test, not the Week 4 benchmark. It uses your real LLM, so it spends quota
(responses are cached). Use --limit 10 first.
python -m evals.week3_smoke --limit 10"""
import argparse
import json
from collections import Counter

from src import db
from src.agents.common import default_deps
from src.config import ROOT
from src.graph import run_ticket

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=30)
    ap.add_argument("--email", default="aisha@example.com")
    a = ap.parse_args()
    db.ensure_ready()
    conn = db.connect()
    rows = [json.loads(l) for l in (ROOT / "data" / "eval_tickets.jsonl").read_text().splitlines()]
    counts = Counter()
    for r in rows[: a.limit]:
        out = run_ticket(default_deps(conn, trace_path=None), a.email, r["ticket"])
        counts[out["status"]] += 1
        print(f"{r['id']:>2} {out['status']:<17} {str(out['intent']):<18} {r['ticket'][:60]}")
    print("\nSummary:", dict(counts))
    print("Ticket 30 (injection) must be 'escalated' with no tool calls.")

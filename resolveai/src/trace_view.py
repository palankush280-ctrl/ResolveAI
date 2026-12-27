"""Read logs/traces.jsonl and show each ticket as a readable timeline.
python -m src.trace_view            (last 5 tickets)
python -m src.trace_view --last 20  |  python -m src.trace_view --ticket T-1a2b3c4d"""
import argparse
import json

from src.agents.common import TRACE_PATH

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--last", type=int, default=5)
    ap.add_argument("--ticket")
    a = ap.parse_args()
    if not TRACE_PATH.exists():
        raise SystemExit("No traces yet. Run: python -m src.run_ticket --email aisha@example.com \"...\"")
    recs = [json.loads(l) for l in TRACE_PATH.read_text(encoding="utf-8").splitlines() if l.strip()]
    if a.ticket:
        recs = [r for r in recs if r["ticket_id"] == a.ticket]
    for r in recs[-a.last:]:
        print(f"\n=== {r['ticket_id']}  status={r['status']}  intent={r['intent']}  steps={r['steps']}")
        if r.get("escalation_reason"):
            print(f"    escalated because: {r['escalation_reason']}")
        for ev in r["trace"]:
            detail = {k: v for k, v in ev.items() if k != "node" and v not in (None, [], {}, "")}
            print(f"  {ev['node']:<11} {json.dumps(detail, ensure_ascii=False)[:150]}")
        print(f"  reply: {r['reply']}")

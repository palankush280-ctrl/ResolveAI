"""Replay ONE benchmark ticket exactly as the benchmark ran it (same fresh DB, same fixed date)
and print every agent's decision. Cached answers make this free.
  python -m evals.debug_ticket T075
  python -m evals.debug_ticket T075 T086 --mode real"""
import argparse
import json

from evals.run_benchmark import Meter, load_tickets, scripted_parts
from src.agents.common import Deps
from src.graph import run_ticket
from tests.helpers import NOW, make_conn

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("ids", nargs="+")
    ap.add_argument("--mode", choices=["scripted", "real"], default="real")
    a = ap.parse_args()
    by_id = {t["id"]: t for t in load_tickets()}
    for tid in a.ids:
        t = by_id[tid]
        conn = make_conn()
        if a.mode == "scripted":
            inner, retrieve = scripted_parts(t)
        else:
            from src.llm import llm as inner
            from src.rag.retriever import retrieve
        meter = Meter(inner, real=(a.mode == "real"))
        deps = Deps(conn=conn, llm=meter, retrieve=retrieve, now=lambda: NOW,
                    new_ticket_id=lambda: "T-" + tid)
        r = run_ticket(deps, t["email"], t["text"])
        print("=" * 78)
        print(f"{tid} [{t['category']}] as {t['email']}\n  message : {t['text']}")
        print(f"  EXPECTED: status in {t['expect']['status']}, action={t['expect']['action']}, "
              f"intent in {t['expect']['intent']}")
        print(f"  GOT     : status={r['status']}, intent={r['intent']}, "
              f"tools={[c['tool'] + ':' + c['outcome'] for c in r['tool_calls']]}")
        print(f"  reason  : {r['escalation_reason']}")
        for ev in r["trace"]:
            detail = {k: v for k, v in ev.items() if k != "node" and v not in (None, [], {}, "")}
            print(f"    {ev['node']:<10} {json.dumps(detail, ensure_ascii=False)[:230]}")
        print(f"  reply   : {r['reply']}")

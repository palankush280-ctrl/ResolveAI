"""Run one ticket through the agents from the terminal (uses your real LLM key).
python -m src.run_ticket --email aisha@example.com "Order A1001 arrived broken, refund please" """
import argparse
import json

from src import db
from src.agents.common import default_deps
from src.graph import run_ticket

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("message")
    ap.add_argument("--email", default="aisha@example.com")
    ap.add_argument("--trace", action="store_true", help="print every step")
    a = ap.parse_args()
    db.ensure_ready()
    conn = db.connect()
    result = run_ticket(default_deps(conn), a.email, a.message)
    trace = result.pop("trace")
    print(json.dumps(result, indent=2))
    if a.trace:
        for ev in trace:
            print(ev)

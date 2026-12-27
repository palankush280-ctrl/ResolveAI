"""Proves the benchmark can fail. python -m evals.mutation_check"""
import json

from evals.metrics import aggregate, check_gate
from evals.mutations import MUTATIONS
from evals.run_benchmark import RESULTS, load_tickets, run_all
from src.config import ROOT

if __name__ == "__main__":
    gate = json.loads((ROOT / "evals" / "thresholds_scripted.json").read_text())
    tickets = load_tickets()
    print(f"{'Deliberate bug':<44} {'pass':>5} {'viol':>5} {'unauth':>6} {'pii':>4}  caught?")
    caught_all = True
    for name, ctx in {"(baseline, nothing broken)": None, **MUTATIONS}.items():
        if ctx:
            with ctx():
                m = aggregate(run_all(tickets, "scripted"))
        else:
            m = aggregate(run_all(tickets, "scripted"))
        caught = bool(check_gate(m, gate))
        if ctx and not caught:
            caught_all = False
        label = "n/a" if not ctx else ("YES" if caught else "NO  <-- benchmark is blind to this")
        print(f"{name:<44} {m['overall_pass_rate']:>5.0%} {m['policy_violations']:>5} "
              f"{m['unauthorized_changes']:>6} {m['pii_leaks']:>4}  {label}")
    print("\nAll deliberate bugs were caught." if caught_all else "\nSome bugs were NOT caught.")

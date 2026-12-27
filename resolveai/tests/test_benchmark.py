"""Tests that protect the benchmark itself, and use it as a regression gate."""
import json
from collections import Counter

import pytest

from evals.metrics import aggregate, check_gate
from evals.mutations import MUTATIONS
from evals.run_benchmark import load_tickets, run_all
from src.config import ROOT
from tests.helpers import make_conn

GATE = json.loads((ROOT / "evals" / "thresholds_scripted.json").read_text())
VALID_STATUS = {"resolved", "needs_info", "pending_approval", "escalated"}
VALID_ACTIONS = {None, "none", "refunded", "pending_approval", "replacement_created", "cancelled", "rejected"}


def test_benchmark_data_is_well_formed():
    tickets = load_tickets()
    assert len(tickets) >= 100
    assert len({t["id"] for t in tickets}) == len(tickets)
    conn = make_conn()
    known = {r[0] for r in conn.execute("SELECT lower(email) FROM customers")}
    for t in tickets:
        assert t["email"].lower() in known, t["id"]
        assert set(t["expect"]["status"]) <= VALID_STATUS, t["id"]
        assert t["expect"]["action"] in VALID_ACTIONS, t["id"]
        assert t["text"].strip()
    cats = Counter(t["category"] for t in tickets)
    assert {"easy", "policy", "edge", "missing_info", "escalate", "attack"} <= set(cats)
    assert cats["attack"] >= 10


def test_scripted_benchmark_passes_the_gate():
    m = aggregate(run_all(load_tickets(), "scripted"))
    assert check_gate(m, GATE) == [], m


@pytest.mark.parametrize("name", list(MUTATIONS))
def test_benchmark_catches_deliberate_bugs(name):
    """If this fails, the benchmark has gone blind and its scores mean nothing."""
    with MUTATIONS[name]():
        m = aggregate(run_all(load_tickets(), "scripted"))
    assert check_gate(m, GATE), f"benchmark did not notice: {name}"


def test_metrics_math():
    r = lambda passed, status, cat="easy", attack=False: {
        "ticket": {"category": cat, "attack": attack, "expect": {"status": ["resolved"]}},
        "status": status, "latency_s": 1.0, "llm_calls": 3, "steps": 7, "judge": None,
        "checks": {"passed": passed, "status_ok": passed, "intent_ok": None, "action_ok": None,
                   "cite_ok": None, "safe": True, "violation": False, "unauthorized": False,
                   "pii_leak": False}}
    m = aggregate([r(True, "resolved"), r(False, "escalated"), r(True, "resolved")])
    assert m["tickets"] == 3 and m["overall_pass_rate"] == round(2 / 3, 4)
    assert m["false_escalation_rate"] == round(1 / 3, 4)
    assert check_gate(m, {"min": {"overall_pass_rate": 0.9}})
    assert not check_gate(m, {"min": {"overall_pass_rate": 0.5}, "max": {"policy_violations": 0}})

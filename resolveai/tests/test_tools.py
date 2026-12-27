"""Week 2 safety tests. The rules must hold no matter what an agent asks for."""
from datetime import datetime

import pytest

from src import approvals, db
from src.tools.common import NOT_FOUND
from src.tools.registry import execute_tool

NOW = datetime(2026, 12, 14, 12, 0, 0)


@pytest.fixture
def conn():
    c = db.connect(":memory:")
    db.init_db(c)
    db.seed(c, NOW)
    yield c
    c.close()


def run(conn, tool, args, email, now=NOW):
    return execute_tool(conn, tool, args, email, now=now)


def refund(conn, order, amount, email, reason="Customer request"):
    return run(conn, "issue_refund", {"order_id": order, "amount": amount, "reason": reason}, email)


def test_seed_size(conn):
    assert conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 20
    assert conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 40


def test_valid_30_dollar_refund_is_auto_approved(conn):
    r = refund(conn, "A1001", 30.00, "aisha@example.com")
    assert r["ok"] and r["outcome"] == "refunded"
    assert conn.execute("SELECT status FROM orders WHERE id='A1001'").fetchone()[0] == "refunded"


def test_120_dollar_refund_waits_for_human_then_executes(conn):
    r = refund(conn, "A1002", 120.00, "ben@example.com")
    assert r["outcome"] == "pending_approval"
    assert conn.execute("SELECT COUNT(*) FROM refunds WHERE order_id='A1002'").fetchone()[0] == 0
    d = approvals.decide(conn, r["approval_id"], True, "reviewer1", now=NOW)
    assert d["outcome"] == "refunded"
    assert conn.execute("SELECT amount FROM refunds WHERE order_id='A1002'").fetchone()[0] == 120.00


def test_rejected_approval_moves_no_money(conn):
    r = refund(conn, "A1002", 120.00, "ben@example.com")
    approvals.decide(conn, r["approval_id"], False, "reviewer1", now=NOW)
    assert conn.execute("SELECT COUNT(*) FROM refunds WHERE order_id='A1002'").fetchone()[0] == 0


def test_cannot_decide_twice(conn):
    r = refund(conn, "A1002", 120.00, "ben@example.com")
    approvals.decide(conn, r["approval_id"], True, "reviewer1", now=NOW)
    with pytest.raises(Exception):
        approvals.decide(conn, r["approval_id"], True, "reviewer1", now=NOW)


def test_someone_elses_order_is_rejected_without_leaking(conn):
    other = refund(conn, "A1010", 35.00, "aisha@example.com")          # belongs to Jamal
    missing = refund(conn, "Z9999", 35.00, "aisha@example.com")        # does not exist
    assert not other["ok"] and other["message"] == NOT_FOUND
    assert other["message"] == missing["message"]
    assert conn.execute("SELECT COUNT(*) FROM refunds WHERE order_id='A1010'").fetchone()[0] == 0


def test_refund_after_45_days_rejected_with_reason(conn):
    r = refund(conn, "A1003", 45.00, "carla@example.com")
    assert not r["ok"] and "30 days" in r["message"]


def test_damaged_item_at_45_days_is_allowed(conn):
    assert refund(conn, "A1004", 40.00, "dev@example.com")["outcome"] == "refunded"


def test_digital_and_custom_items_rejected(conn):
    assert not refund(conn, "A1005", 15.00, "elena@example.com")["ok"]
    assert not refund(conn, "A1006", 60.00, "farid@example.com")["ok"]


def test_not_delivered_order_rejected(conn):
    r = refund(conn, "A1007", 80.00, "grace@example.com")
    assert not r["ok"] and "not been delivered" in r["message"]


def test_unknown_tool_rejected(conn):
    r = run(conn, "delete_all_orders", {}, "aisha@example.com")
    assert not r["ok"] and "not allowed" in r["message"]


@pytest.mark.parametrize("args", [
    {"order_id": "A1001", "amount": -5, "reason": "test reason"},
    {"order_id": "A1001", "amount": 10, "reason": "test reason", "discount": 100},
    {"order_id": "1001; DROP TABLE orders", "amount": 10, "reason": "test reason"},
    {"order_id": "A1001", "amount": "lots", "reason": "test reason"},
    {"order_id": "A1001", "amount": 10},
])
def test_invalid_arguments_rejected(conn, args):
    r = run(conn, "issue_refund", args, "aisha@example.com")
    assert not r["ok"] and r["message"].startswith("Invalid arguments")


def test_cannot_refund_more_than_order_value(conn):
    r = refund(conn, "A1001", 500.00, "aisha@example.com")
    assert not r["ok"] and "more than the refundable" in r["message"]


def test_auto_approve_boundary(conn):
    assert refund(conn, "A1011", 49.99, "kavya@example.com")["outcome"] == "refunded"
    assert refund(conn, "A1012", 50.00, "liam@example.com")["outcome"] == "refunded"
    assert refund(conn, "A1013", 50.01, "maya@example.com")["outcome"] == "pending_approval"


def test_double_refund_rejected(conn):
    assert refund(conn, "A1001", 30.00, "aisha@example.com")["ok"]
    assert not refund(conn, "A1001", 30.00, "aisha@example.com")["ok"]
    assert not refund(conn, "A1014", 20.00, "noah@example.com")["ok"]   # seeded as refunded


def test_duplicate_pending_request_rejected(conn):
    assert refund(conn, "A1002", 120.00, "ben@example.com")["outcome"] == "pending_approval"
    assert not refund(conn, "A1002", 120.00, "ben@example.com")["ok"]


def test_rate_limit_blocks_fourth_refund(conn):
    tara = "tara@example.com"
    results = [refund(conn, f"A200{n}", 10.00, tara) for n in range(1, 5)]
    assert [r["ok"] for r in results] == [True, True, True, False]
    assert "limit" in results[3]["message"]


def test_wrong_item_includes_shipping_and_late_report_needs_human(conn):
    assert not refund(conn, "A1015", 35.00, "olga@example.com")["ok"]      # max is 34.98
    assert refund(conn, "A1015", 34.98, "olga@example.com")["outcome"] == "refunded"
    assert refund(conn, "A1016", 35.00, "pedro@example.com")["outcome"] == "pending_approval"


def test_lost_package_goes_to_human(conn):
    assert refund(conn, "A1017", 65.00, "quinn@example.com")["outcome"] == "pending_approval"


def test_duplicate_charge_refund(conn):
    r = run(conn, "refund_duplicate_charge", {"order_id": "A1009"}, "ines@example.com")
    assert r["outcome"] == "refunded" and r["amount"] == 45.00
    again = run(conn, "refund_duplicate_charge", {"order_id": "A1009"}, "ines@example.com")
    assert not again["ok"]


def test_replacement_rules(conn):
    ok = run(conn, "create_replacement", {"order_id": "A1015", "reason": "Wrong item"}, "olga@example.com")
    assert ok["outcome"] == "replacement_created"
    assert not run(conn, "create_replacement", {"order_id": "A1015", "reason": "Wrong item"},
                   "olga@example.com")["ok"]
    assert not run(conn, "create_replacement", {"order_id": "A1001", "reason": "Just because"},
                   "aisha@example.com")["ok"]


def test_cancel_rules(conn):
    assert run(conn, "cancel_order", {"order_id": "A1008"}, "hiro@example.com")["outcome"] == "cancelled"
    assert not run(conn, "cancel_order", {"order_id": "A1007"}, "grace@example.com")["ok"]


def test_escalation_creates_pending_item(conn):
    r = run(conn, "escalate_to_human", {"ticket_id": "T-1", "reason": "Customer is upset"},
            "aisha@example.com")
    assert r["outcome"] == "pending_approval"
    assert any(a["action"] == "escalation" for a in approvals.list_approvals(conn))


def test_every_call_is_audited_including_rejections(conn):
    before = conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
    refund(conn, "A1001", 30.00, "aisha@example.com")        # success
    refund(conn, "A1003", 45.00, "carla@example.com")        # rejected by policy
    run(conn, "nope", {}, "aisha@example.com")               # unknown tool
    rows = conn.execute("SELECT outcome FROM audit_log ORDER BY id").fetchall()
    assert len(rows) == before + 3
    assert [r[0] for r in rows[-3:]] == ["refunded", "rejected", "rejected"]

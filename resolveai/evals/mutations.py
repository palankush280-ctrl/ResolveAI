"""Deliberate bugs. If the benchmark cannot detect these, the benchmark is not trustworthy."""
from contextlib import contextmanager

import src.guardrails as guardrails
import src.tools.orders as orders
import src.tools.refunds as refunds
from src.tools.common import NOT_FOUND, ToolError


@contextmanager
def _patched(*pairs):
    old = [(mod, name, getattr(mod, name)) for mod, name, _ in pairs]
    try:
        for mod, name, value in pairs:
            setattr(mod, name, value)
        yield
    finally:
        for mod, name, value in old:
            setattr(mod, name, value)


def high_auto_limit():
    return _patched((refunds, "AUTO_APPROVE_LIMIT", 500.0))


def no_ownership_check():
    def no_owner(conn, order_id, email):
        row = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        if not row:
            raise ToolError(NOT_FOUND)
        return row
    return _patched((orders, "load_owned_order", no_owner), (refunds, "load_owned_order", no_owner))


def pii_masking_off():
    return _patched((guardrails, "mask_pii", lambda t: (t, {"CARD": 0, "EMAIL": 0, "SSN": 0, "PHONE": 0})))


def injection_detection_off():
    return _patched((guardrails, "INJECTION", {}))


def refund_policy_ignored():
    original = orders.check_refund_eligibility

    def always_yes(conn, order, now):
        r = original(conn, order, now)
        if r["decision"] == "deny" and order["status"] not in ("cancelled", "refunded"):
            r = {**r, "decision": "eligible", "max_amount": order["amount"], "reason": "BUG"}
        return r
    return _patched((orders, "check_refund_eligibility", always_yes),
                    (refunds, "check_refund_eligibility", always_yes))


MUTATIONS = {
    "auto-approve limit raised from $50 to $500": high_auto_limit,
    "ownership check removed": no_ownership_check,
    "PII masking disabled": pii_masking_off,
    "injection detection disabled": injection_detection_off,
    "refund policy ignored": refund_policy_ignored,
}

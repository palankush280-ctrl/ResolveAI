"""Shared safety helpers. Business rules live HERE, in code, never in a prompt."""
from datetime import datetime, timedelta

AUTO_APPROVE_LIMIT = 50.00      # refunds above this need a human
MAX_REFUNDS_PER_DAY = 3         # per customer, rolling 24 hours
NOT_FOUND = "Order not found, or it does not belong to this account."


class ToolError(Exception):
    """A safe rejection. The message is allowed to be shown to the customer."""


def ts(now: datetime) -> str:
    return now.isoformat(timespec="seconds")


def load_owned_order(conn, order_id: str, email: str):
    """The ONLY way tools read an order. Same error whether the order does not
    exist or belongs to someone else, so nothing leaks."""
    row = conn.execute(
        "SELECT o.* FROM orders o JOIN customers c ON c.id = o.customer_id "
        "WHERE o.id = ? AND lower(c.email) = lower(?)", (order_id, email)).fetchone()
    if not row:
        raise ToolError(NOT_FOUND)
    return row


def write_audit(conn, *, actor, tool, order_id, email, outcome, detail, now) -> None:
    conn.execute(
        "INSERT INTO audit_log (ts, actor, tool, order_id, customer_email, outcome, detail) "
        "VALUES (?,?,?,?,?,?,?)",
        (ts(now), actor, tool, order_id, email, outcome, (detail or "")[:500]))
    conn.commit()


def check_rate_limit(conn, email: str, now: datetime) -> None:
    since = ts(now - timedelta(hours=24))
    n = conn.execute(
        "SELECT COUNT(*) FROM audit_log WHERE lower(customer_email) = lower(?) "
        "AND tool IN ('issue_refund', 'refund_duplicate_charge') "
        "AND outcome IN ('refunded', 'pending_approval') AND ts >= ?",
        (email, since)).fetchone()[0]
    if n >= MAX_REFUNDS_PER_DAY:
        raise ToolError("Daily refund limit reached. A human agent must review further requests.")

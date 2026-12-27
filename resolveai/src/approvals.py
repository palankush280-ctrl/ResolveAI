"""Human-in-the-loop queue. Risky actions wait here as 'pending'."""
from datetime import datetime

from src.tools.common import ToolError, ts, write_audit


def create_pending(conn, *, action, order_id, amount, kind, reason, note, email, now) -> int:
    cur = conn.execute(
        "INSERT INTO approvals (action, order_id, amount, kind, reason, note, requested_by, created_at) "
        "VALUES (?,?,?,?,?,?,?,?)", (action, order_id, amount, kind, reason, note, email, ts(now)))
    conn.commit()
    return cur.lastrowid


def pending_exists(conn, order_id: str, action: str, kind: str | None = None) -> bool:
    q = "SELECT 1 FROM approvals WHERE status='pending' AND order_id=? AND action=?"
    params = [order_id, action]
    if kind:
        q += " AND kind=?"
        params.append(kind)
    return conn.execute(q, params).fetchone() is not None


def list_approvals(conn, status: str | None = "pending") -> list[dict]:
    base = ("SELECT a.*, t.message AS ticket_message FROM approvals a "
            "LEFT JOIN tickets t ON t.id = a.ticket_id")
    if status:
        rows = conn.execute(base + " WHERE a.status=? ORDER BY a.id", (status,)).fetchall()
    else:
        rows = conn.execute(base + " ORDER BY a.id").fetchall()
    return [dict(r) for r in rows]


def _customer_message(row, status: str, custom: str) -> str:
    """What the customer is told when a human decides. Staff can write their own."""
    if custom.strip():
        return custom.strip()
    if row["action"] == "escalation":
        return "Our team has reviewed your request."
    if status == "rejected":
        return "Our team reviewed your request and was unable to approve it."
    if row["action"] == "replacement":
        return "Your replacement has been approved and will be shipped free of charge."
    if row["kind"] == "duplicate_charge":
        return f"The duplicate charge of ${row['amount']:.2f} has been refunded."
    return f"Your refund of ${row['amount']:.2f} has been approved and issued."


def close_ticket(conn, ticket_id, message: str, reviewer: str, now: datetime) -> None:
    """Marks the customer's ticket as resolved by a person, with the person's message."""
    if ticket_id:
        conn.execute("UPDATE tickets SET status='resolved', staff_reply=?, handled_by=?, handled_at=? "
                     "WHERE id=?", (message, reviewer, ts(now), ticket_id))
        conn.commit()


def _close(conn, approval_id, status, reviewer, note, now):
    conn.execute("UPDATE approvals SET status=?, reviewer=?, decision_note=?, decided_at=? WHERE id=?",
                 (status, reviewer, note, ts(now), approval_id))
    conn.commit()


def decide(conn, approval_id: int, approve: bool, reviewer: str,
           note: str = "", now: datetime | None = None, message: str = "") -> dict:
    from src.tools import refunds            # lazy import avoids a circular import
    from src.tools.orders import check_refund_eligibility

    now = now or datetime.now()
    row = conn.execute("SELECT * FROM approvals WHERE id=?", (approval_id,)).fetchone()
    if not row:
        raise ToolError("Approval not found.")
    if row["status"] != "pending":
        raise ToolError(f"This request was already {row['status']}.")

    def finish(status, text, outcome):
        _close(conn, approval_id, status, reviewer, note or text, now)
        write_audit(conn, actor=reviewer, tool="approval_decision", order_id=row["order_id"],
                    email=row["requested_by"], outcome=outcome,
                    detail=f"approval {approval_id} ({row['action']}): {text}", now=now)
        close_ticket(conn, row["ticket_id"], _customer_message(row, status, message), reviewer, now)
        return {"ok": True, "outcome": outcome, "message": text, "approval_id": approval_id}

    if not approve:
        return finish("rejected", "Rejected by reviewer.", "rejected")

    if row["action"] == "escalation":
        return finish("approved", "Escalation handled by a human.", "approved")

    order = conn.execute("SELECT * FROM orders WHERE id=?", (row["order_id"],)).fetchone()
    if not order:
        return finish("rejected", "Order no longer exists.", "rejected")

    # Re-check the rules at decision time. A human cannot override a hard 'deny'.
    if row["action"] == "refund" and row["kind"] == "purchase":
        elig = check_refund_eligibility(conn, order, now)
        if elig["decision"] == "deny" or row["amount"] > elig["max_amount"] + 0.005:
            return finish("rejected", f"No longer refundable: {elig['reason']}", "rejected")
        refunds.execute_refund(conn, order["id"], row["amount"], row["reason"],
                               "purchase", reviewer, now)
        return finish("approved", f"Refund of ${row['amount']:.2f} issued.", "refunded")

    if row["action"] == "refund" and row["kind"] == "duplicate_charge":
        if refunds.duplicate_remaining(conn, order) < row["amount"] - 0.005:
            return finish("rejected", "Duplicate charge already refunded.", "rejected")
        refunds.execute_refund(conn, order["id"], row["amount"], row["reason"],
                               "duplicate_charge", reviewer, now)
        return finish("approved", f"Duplicate charge of ${row['amount']:.2f} refunded.", "refunded")

    if row["action"] == "replacement":
        refunds.execute_replacement(conn, order["id"], row["reason"], now)
        return finish("approved", "Replacement created.", "replacement_created")

    return finish("rejected", "Unknown action.", "rejected")

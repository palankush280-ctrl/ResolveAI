from datetime import datetime

from src import approvals
from src.tools.common import (AUTO_APPROVE_LIMIT, ToolError, check_rate_limit,
                              load_owned_order, ts)
from src.tools.orders import check_refund_eligibility


def execute_refund(conn, order_id, amount, reason, kind, approved_by, now) -> int:
    """Actually moves the money (in this fake system: writes the row)."""
    cur = conn.execute(
        "INSERT INTO refunds (order_id, amount, reason, kind, status, approved_by, created_at) "
        "VALUES (?,?,?,?,?,?,?)",
        (order_id, round(amount, 2), reason, kind, "completed", approved_by, ts(now)))
    if kind == "purchase":
        order = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        if check_refund_eligibility(conn, order, now)["max_amount"] <= 0.005:
            conn.execute("UPDATE orders SET status='refunded' WHERE id=?", (order_id,))
    conn.commit()
    return cur.lastrowid


def execute_replacement(conn, order_id, reason, now) -> int:
    cur = conn.execute("INSERT INTO replacements (order_id, reason, created_at) VALUES (?,?,?)",
                       (order_id, reason, ts(now)))
    conn.commit()
    return cur.lastrowid


def duplicate_remaining(conn, order) -> float:
    paid = conn.execute("SELECT COALESCE(SUM(amount),0) FROM payments WHERE order_id=?",
                        (order["id"],)).fetchone()[0]
    already = conn.execute("SELECT COALESCE(SUM(amount),0) FROM refunds "
                           "WHERE order_id=? AND kind='duplicate_charge'", (order["id"],)).fetchone()[0]
    return round(paid - (order["amount"] + order["shipping_fee"]) - already, 2)


def issue_refund(conn, email, args, now: datetime):
    order = load_owned_order(conn, args.order_id, email)
    check_rate_limit(conn, email, now)
    elig = check_refund_eligibility(conn, order, now)
    if elig["decision"] == "deny":
        raise ToolError(f"Refund not allowed: {elig['reason']}")
    amount = round(args.amount, 2)
    if amount > elig["max_amount"] + 0.005:
        raise ToolError(f"Requested ${amount:.2f} is more than the refundable "
                        f"${elig['max_amount']:.2f}.")
    if approvals.pending_exists(conn, order["id"], "refund", "purchase"):
        raise ToolError("A refund request for this order is already waiting for review.")

    over_limit = amount > AUTO_APPROVE_LIMIT + 1e-9
    if elig["decision"] == "needs_human" or over_limit:
        why = elig["reason"] if elig["decision"] == "needs_human" else \
            f"${amount:.2f} is above the ${AUTO_APPROVE_LIMIT:.0f} auto-approve limit."
        aid = approvals.create_pending(conn, action="refund", order_id=order["id"], amount=amount,
                                       kind="purchase", reason=args.reason, note=why,
                                       email=email, now=now)
        return {"outcome": "pending_approval", "approval_id": aid,
                "message": f"Sent to a human for review: {why}"}

    rid = execute_refund(conn, order["id"], amount, args.reason, "purchase", "auto-policy", now)
    return {"outcome": "refunded", "refund_id": rid, "amount": amount,
            "return_required": elig["return_required"],
            "message": f"Refund of ${amount:.2f} approved."}


def refund_duplicate_charge(conn, email, args, now):
    order = load_owned_order(conn, args.order_id, email)
    check_rate_limit(conn, email, now)
    remaining = duplicate_remaining(conn, order)
    if remaining <= 0.005:
        raise ToolError("No unrefunded duplicate charge was found on this order.")
    if approvals.pending_exists(conn, order["id"], "refund", "duplicate_charge"):
        raise ToolError("A refund request for this order is already waiting for review.")
    if remaining > AUTO_APPROVE_LIMIT + 1e-9:
        aid = approvals.create_pending(conn, action="refund", order_id=order["id"], amount=remaining,
                                       kind="duplicate_charge", reason="Duplicate charge",
                                       note="Above auto-approve limit.", email=email, now=now)
        return {"outcome": "pending_approval", "approval_id": aid,
                "message": "Duplicate charge confirmed; sent to a human for approval."}
    rid = execute_refund(conn, order["id"], remaining, "Duplicate charge",
                         "duplicate_charge", "auto-policy", now)
    return {"outcome": "refunded", "refund_id": rid, "amount": remaining,
            "message": f"Duplicate charge of ${remaining:.2f} refunded."}


def create_replacement(conn, email, args, now):
    order = load_owned_order(conn, args.order_id, email)
    if order["issue"] not in ("damaged", "defective", "wrong_item"):
        raise ToolError("Replacements are only available for damaged, defective, or wrong items.")
    if conn.execute("SELECT 1 FROM replacements WHERE order_id=?", (order["id"],)).fetchone():
        raise ToolError("A replacement was already created for this order.")
    if approvals.pending_exists(conn, order["id"], "replacement"):
        raise ToolError("A replacement request for this order is already waiting for review.")
    elig = check_refund_eligibility(conn, order, now)
    if elig["decision"] == "deny":
        raise ToolError(f"Replacement not allowed: {elig['reason']}")
    if elig["decision"] == "needs_human":
        aid = approvals.create_pending(conn, action="replacement", order_id=order["id"], amount=None,
                                       kind=None, reason=args.reason, note=elig["reason"],
                                       email=email, now=now)
        return {"outcome": "pending_approval", "approval_id": aid,
                "message": f"Sent to a human for review: {elig['reason']}"}
    rid = execute_replacement(conn, order["id"], args.reason, now)
    return {"outcome": "replacement_created", "replacement_id": rid,
            "message": "Replacement will be shipped free of charge."}


def cancel_order(conn, email, args, now):
    order = load_owned_order(conn, args.order_id, email)
    if order["status"] == "cancelled":
        raise ToolError("This order is already cancelled.")
    if order["status"] == "delivered":
        raise ToolError("This order has already been delivered, so it cannot be cancelled. "
                        "If you would like your money back, please ask for a refund.")
    if order["status"] != "processing":
        raise ToolError("This order has already shipped and cannot be cancelled. "
                        "Wait for delivery and use the return process.")
    conn.execute("UPDATE orders SET status='cancelled' WHERE id=?", (order["id"],))
    total = round(order["amount"] + order["shipping_fee"], 2)
    execute_refund(conn, order["id"], total, "Cancelled before shipping", "cancellation",
                   "auto-policy", now)
    return {"outcome": "cancelled", "message": f"Order cancelled; ${total:.2f} will be returned."}


def escalate_to_human(conn, email, args, now):
    aid = approvals.create_pending(conn, action="escalation", order_id=None, amount=None, kind=None,
                                   reason=args.reason, note=f"ticket {args.ticket_id}",
                                   email=email, now=now)
    return {"outcome": "pending_approval", "approval_id": aid,
            "message": "A human agent will take over this ticket."}

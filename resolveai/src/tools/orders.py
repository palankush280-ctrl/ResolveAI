from datetime import date, datetime

from src.tools.common import ToolError, load_owned_order


def _days_since(day: str, now: datetime) -> int:
    return (now.date() - date.fromisoformat(day)).days


def check_refund_eligibility(conn, order, now: datetime) -> dict:
    """ShopEasy refund policy as code.
    decision: 'eligible' (policy clearly allows) | 'needs_human' | 'deny'.
    max_amount is what is still refundable after earlier refunds."""
    amount, ship = order["amount"], order["shipping_fee"]
    refunded = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM refunds WHERE order_id = ? AND kind = 'purchase'",
        (order["id"],)).fetchone()[0]

    def out(decision, reason, base, rule, return_required=True, days=None):
        remaining = round(max(base - refunded, 0), 2)
        if decision != "deny" and remaining <= 0.005:
            decision, reason, remaining = "deny", "This order has already been fully refunded.", 0.0
        if decision == "deny":
            remaining = 0.0
        return {"decision": decision, "reason": reason, "max_amount": remaining,
                "rule": rule, "return_required": return_required, "days_since_delivery": days}

    if order["status"] == "cancelled":
        return out("deny", "The order was cancelled.", 0, "cancellation_policy")
    if order["status"] == "refunded":
        return out("deny", "This order has already been refunded.", 0, "refund_policy")

    if order["delivered_at"] is None:
        if order["status"] == "shipped" and order["shipped_at"] \
                and _days_since(order["shipped_at"], now) >= 14:
            return out("needs_human", "Shipped over 10 business days ago and not delivered; "
                       "possible lost package.", amount + ship, "shipping_policy")
        return out("deny", "The order has not been delivered yet. Wait for delivery, "
                   "or cancel it if it has not shipped.", 0, "shipping_policy")

    d = _days_since(order["delivered_at"], now)
    issue, category = order["issue"], order["category"]

    if issue in ("damaged", "defective"):
        if d <= 60:
            return out("eligible", "Damaged or defective items are refundable within 60 days.",
                       amount + ship, "refund_policy", return_required=amount >= 25, days=d)
        return out("deny", f"Delivered {d} days ago; damaged or defective items are "
                   "refundable within 60 days.", 0, "refund_policy", days=d)
    if issue == "wrong_item":
        if d <= 7:
            return out("eligible", "Wrong item reported within 7 days.",
                       amount + ship, "wrong_item_policy", days=d)
        return out("needs_human", f"Wrong item reported {d} days after delivery; "
                   "reports after 7 days need review.", amount + ship, "wrong_item_policy", days=d)
    if category == "digital":
        return out("deny", "Digital products cannot be refunded once downloaded.",
                   0, "refund_policy", days=d)
    if category == "custom":
        return out("deny", "Custom items can only be refunded if defective.",
                   0, "refund_policy", days=d)
    if d <= 30:
        return out("eligible", "Within the 30-day refund window.", amount, "refund_policy", days=d)
    return out("deny", f"Delivered {d} days ago; the refund window is 30 days.",
               0, "refund_policy", days=d)


def get_order(conn, email, args, now):
    order = load_owned_order(conn, args.order_id, email)
    return {"outcome": "ok", "message": "Order found.", "order": dict(order)}


def list_customer_orders(conn, email, args, now):
    rows = conn.execute(
        "SELECT o.* FROM orders o JOIN customers c ON c.id = o.customer_id "
        "WHERE lower(c.email) = lower(?) ORDER BY o.ordered_at DESC", (email,)).fetchall()
    if not rows:
        raise ToolError("Could not verify the customer.")
    return {"outcome": "ok", "message": f"{len(rows)} orders.", "orders": [dict(r) for r in rows]}


def refund_eligibility_tool(conn, email, args, now):
    order = load_owned_order(conn, args.order_id, email)
    return {"outcome": "ok", "message": "Eligibility checked.",
            "eligibility": check_refund_eligibility(conn, order, now)}

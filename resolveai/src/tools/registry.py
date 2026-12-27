"""The ONLY entry point agents use to act. Everything goes through here:
allowlist -> strict validation -> tool -> audit log. Failures never crash."""
from datetime import datetime

from pydantic import ValidationError

from src.tools import orders, refunds
from src.tools.common import ToolError, write_audit
from src.tools.schemas import EscalateArgs, NoArgs, OrderArgs, ReasonArgs, RefundArgs

TOOLS = {
    "get_order": (OrderArgs, orders.get_order),
    "list_customer_orders": (NoArgs, orders.list_customer_orders),
    "check_refund_eligibility": (OrderArgs, orders.refund_eligibility_tool),
    "issue_refund": (RefundArgs, refunds.issue_refund),
    "refund_duplicate_charge": (OrderArgs, refunds.refund_duplicate_charge),
    "create_replacement": (ReasonArgs, refunds.create_replacement),
    "cancel_order": (OrderArgs, refunds.cancel_order),
    "escalate_to_human": (EscalateArgs, refunds.escalate_to_human),
}


def execute_tool(conn, tool: str, args: dict, customer_email: str, *,
                 actor: str = "agent", now: datetime | None = None) -> dict:
    now = now or datetime.now()
    order_id = args.get("order_id") if isinstance(args, dict) else None
    try:
        if tool not in TOOLS:
            raise ToolError(f"Tool '{tool}' is not allowed.")
        model, fn = TOOLS[tool]
        try:
            parsed = model(**(args or {}))
        except (ValidationError, TypeError) as e:
            detail = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()) \
                if isinstance(e, ValidationError) else "arguments must be an object"
            raise ToolError(f"Invalid arguments: {detail}")
        result = fn(conn, customer_email, parsed, now)
        result["ok"] = True
    except ToolError as e:
        result = {"ok": False, "outcome": "rejected", "message": str(e)}
    except Exception as e:                      # never let a bug become an unsafe action
        conn.rollback()
        result = {"ok": False, "outcome": "error",
                  "message": "Internal error. Escalate this ticket to a human."}
        result["_debug"] = type(e).__name__
    write_audit(conn, actor=actor, tool=tool, order_id=order_id, email=customer_email,
                outcome=result["outcome"], detail=result["message"], now=now)
    result.pop("_debug", None)
    return result

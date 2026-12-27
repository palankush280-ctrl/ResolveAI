"""Supervisor: plain-Python rules that decide the plan, enforce the step budget,
and own escalation. An LLM is NOT trusted to decide when to hand off to a human."""
from src.agents.common import MAX_STEPS
from src.tools.registry import execute_tool
from src.pii import mask_pii

REFUND_LIKE = {"refund", "damaged_item", "wrong_item", "lost_package"}
SINGLE_TOOL = {"order_status", "duplicate_charge", "cancel_order"}
MIN_CONFIDENCE = 0.5

TAIL = ["reply", "qa", "finalize"]


def make_plan(intent: str) -> list:
    if intent == "policy_question":
        return ["knowledge"] + TAIL
    if intent in REFUND_LIKE:
        return ["knowledge", "action"] + TAIL
    if intent in SINGLE_TOOL:
        return ["action"] + TAIL
    return []


def supervisor_node(state: dict, deps) -> dict:
    t = state["triage"]
    steps = state.get("steps", 0) + 1
    reason = None
    if t["sentiment"] == "angry":
        reason = "Customer is angry; a human should respond."
    elif t["confidence"] < MIN_CONFIDENCE:
        reason = f"Low triage confidence ({t['confidence']:.2f})."
    elif t["intent"] == "needs_human_action":
        reason = "This request needs an action that has no automated tool yet."
    elif t["intent"] == "other":
        reason = "Could not tell what the customer needs."
    plan = make_plan(t["intent"])
    if not reason and not plan:
        reason = "No plan for this intent."
    update = {"plan": plan, "steps": steps,
              "trace": [{"node": "supervisor", "plan": plan, "escalate": reason}]}
    if reason:
        update["escalation_reason"] = reason
    return update


def route(state: dict) -> str:
    """Used after every node. Escalation and the step budget always win."""
    if state.get("escalation_reason") or state.get("steps", 0) >= MAX_STEPS:
        return "escalate"
    plan = state.get("plan") or []
    return plan[0] if plan else "finalize"


def escalate_node(state: dict, deps) -> dict:
    reason = state.get("escalation_reason") or "Step limit reached."
    tid = state["ticket_id"]
    safe_reason = mask_pii(reason)[0][:300]
    result = execute_tool(deps.conn, "escalate_to_human",
                          {"ticket_id": tid, "reason": safe_reason},
                          state["customer_email"], actor="supervisor", now=deps.now())
    if reason.startswith("System error"):
        reply = ("Sorry, we are having technical trouble. I've passed your request to a human agent "
                 f"who will follow up with you. Your reference is {tid}.")
    elif state.get("guard", {}).get("injection"):
        reply = ("I can't act on that request, but I've passed your message to a human "
                 f"team member who will review it. Your reference is {tid}.")
    elif state.get("triage", {}).get("sentiment") == "angry":
        reply = ("I'm sorry for the trouble. I've passed your request to a human agent "
                 f"who will follow up with you. Your reference is {tid}.")
    else:
        reply = ("I've passed your request to a human agent who will follow up with you. "
                 f"Your reference is {tid}.")
    return {"status": "escalated", "escalation_reason": reason, "reply": reply, "plan": [],
            "steps": state.get("steps", 0) + 1,
            "trace": [{"node": "escalate", "reason": safe_reason, "approval": result.get("approval_id")}]}

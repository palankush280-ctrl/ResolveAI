"""LangGraph workflow: guard -> triage -> supervisor -> (knowledge) -> (action)
-> reply -> qa -> finalize, with escalation reachable from every step."""
import logging

from langgraph.graph import END, START, StateGraph

from src.agents.action import action_node
from src.agents.common import Deps, TicketState
from src.agents.knowledge import knowledge_node
from src.agents.qa import qa_node
from src.agents.reply import reply_node
from src.agents.supervisor import escalate_node, route, supervisor_node
from src.agents.triage import triage_node
from src.guardrails import guard_node
from src.tracing import write_trace

log = logging.getLogger("resolveai.graph")
SAFE_REPLY = ("Sorry, we are having technical trouble. I have passed your request to a human "
              "agent who will follow up with you.")
TARGETS = ["triage", "supervisor", "knowledge", "action", "reply", "qa", "finalize", "escalate"]


def finalize_node(state: dict, deps) -> dict:
    kind = (state.get("action") or {}).get("kind")
    status = {"needs_info": "needs_info", "pending_approval": "pending_approval"}.get(kind, "resolved")
    return {"status": status, "plan": [], "trace": [{"node": "finalize", "status": status}]}


def _safe(name, fn, deps):
    """A failing node (model outage, quota, database error) must never crash a ticket.
    It records the error and sends the ticket to a human instead."""
    def run(state):
        try:
            return fn(state, deps)
        except Exception as e:
            log.exception("node %s failed", name)
            err = type(e).__name__
            if name in ("escalate", "finalize"):      # nothing left to route to: finish safely
                return {"status": "escalated", "reply": state.get("reply") or SAFE_REPLY, "plan": [],
                        "escalation_reason": state.get("escalation_reason") or f"System error in {name}: {err}",
                        "trace": [{"node": name, "system_error": err}]}
            return {"escalation_reason": f"System error in {name}: {err}", "plan": [],
                    "steps": state.get("steps", 0) + 1, "trace": [{"node": name, "system_error": err}]}
    return run


def build_graph(deps: Deps):
    g = StateGraph(TicketState)
    nodes = {"guard": guard_node, "triage": triage_node, "supervisor": supervisor_node,
             "knowledge": knowledge_node, "action": action_node, "reply": reply_node,
             "qa": qa_node, "finalize": finalize_node, "escalate": escalate_node}
    for name, fn in nodes.items():
        g.add_node(name, _safe(name, fn, deps))
    g.add_edge(START, "guard")
    for name in ["guard", "triage", "supervisor", "knowledge", "action", "reply", "qa"]:
        g.add_conditional_edges(name, route, {t: t for t in TARGETS})
    g.add_edge("finalize", END)
    g.add_edge("escalate", END)
    return g.compile()


def run_ticket(deps: Deps, customer_email: str, message: str) -> dict:
    """The one function the API and CLI call. customer_email is trusted input from the
    caller (in a real system: the logged-in user), never something the ticket can change."""
    state = {"ticket_id": deps.new_ticket_id(), "customer_email": customer_email,
             "raw_text": message, "steps": 0, "reply_attempts": 0, "trace": []}
    final = build_graph(deps).invoke(state, {"recursion_limit": 40})
    system_error = next((e["system_error"] for e in final["trace"] if "system_error" in e), None)
    escalated_to = next((e["approval"] for e in final["trace"]
                         if e.get("node") == "escalate" and e.get("approval")), None)
    approval_id = escalated_to or (final.get("action") or {}).get("approval_id")
    result = {
        "approval_id": approval_id, "ticket_id": final["ticket_id"], "status": final.get("status", "escalated"),
        "reply": final.get("reply") or SAFE_REPLY, "system_error": system_error,
        "intent": (final.get("triage") or {}).get("intent"),
        "escalation_reason": final.get("escalation_reason"),
        "citations": (final.get("policy") or {}).get("citations", []),
        "tool_calls": (final.get("action") or {}).get("calls", []),
        "steps": final.get("steps"), "trace": final["trace"],
    }
    if deps.trace_path:
        write_trace(deps.trace_path, result)
    return result

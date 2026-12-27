"""QA agent: checks the draft reply before it is sent. Rule checks run in code and
always run; an optional LLM score can be added on top. Rules catch the costly mistakes:
promising something that did not happen, or leaking personal data."""
import json
import re

from src.agents.common import advance
from src.pii import EMAIL, mask_pii

PLACEHOLDER = re.compile(r"\[(?:EMAIL|CARD|PHONE|SSN)\]")
REFUND_PROMISE = re.compile(
    r"\b(?:we|i)(?:'ve| have) (?:issued|processed|approved|refunded)\b"
    r"|\brefund (?:has been|is|was) (?:issued|processed|approved|completed)\b"
    r"|\byour refund (?:is|has been) (?:on its way|issued|approved|processed)\b", re.I)
REPLACEMENT_PROMISE = re.compile(
    r"\breplacement (?:has been|will be|is being) (?:shipped|sent|created|arranged)\b", re.I)

QA_SYSTEM = """ROLE: qa
Score this customer support reply from 1 to 5 for politeness, clarity, and accuracy against the FACTS.
Reply with JSON only: {"score": number, "problems": [str]}"""


def check_reply(reply: str, facts: dict) -> list:
    issues = []
    kind = facts.get("kind")
    if not 10 <= len(reply) <= 1200:
        issues.append("reply length is out of range")
    if REFUND_PROMISE.search(reply) and kind not in ("refunded", "cancelled"):
        issues.append("promises a refund that did not happen")
    if REPLACEMENT_PROMISE.search(reply) and kind != "replacement_created":
        issues.append("promises a replacement that was not created")
    if EMAIL.search(reply):
        issues.append("contains an email address")
    if PLACEHOLDER.search(reply):
        issues.append("contains a PII placeholder")
    if any(mask_pii(reply)[1][k] for k in ("CARD", "SSN", "PHONE")):
        issues.append("contains personal numbers")
    if kind == "pending_approval" and not re.search(r"review|human", reply, re.I):
        issues.append("does not say the request is waiting for human review")
    return issues


def qa_node(state: dict, deps) -> dict:
    from src.agents.reply import build_facts
    facts = build_facts(state)
    issues = check_reply(state["reply"], facts)
    score = 5 if not issues else 2
    if deps.qa_llm and not issues:
        try:
            raw = deps.llm(f"FACTS:\n{json.dumps(facts)}\n\nREPLY:\n{state['reply']}",
                           system=QA_SYSTEM, json_mode=True)
            score = int(json.loads(raw)["score"])
            if score < 3:
                issues.append("LLM judge scored the reply below 3")
        except Exception:
            pass                                    # the rule checks already passed
    attempts = state.get("reply_attempts", 0)
    update = {"qa": {"passed": not issues, "issues": issues, "score": score},
              "steps": state.get("steps", 0) + 1,
              "trace": [{"node": "qa", "passed": not issues, "issues": issues, "attempt": attempts}]}
    if not issues:
        update["plan"] = advance(state)
    elif attempts < 3:                              # retry: LLM, LLM again, then safe template
        update["plan"] = ["reply", "qa", "finalize"]
    else:
        update["escalation_reason"] = "Reply failed QA checks: " + "; ".join(issues)
    return update

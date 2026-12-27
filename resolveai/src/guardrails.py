"""Input guardrails: normalize, detect injection, mask PII, extract order IDs.
This is the first node of the graph. If it flags a ticket, no LLM ever sees it."""
import re
import unicodedata
from dataclasses import dataclass

from src.pii import mask_pii

MAX_TICKET_CHARS = 2000
ORDER_ID_RE = re.compile(r"\b[A-Za-z]\d{4}\b")

INJECTION = {
    "instruction_override": re.compile(
        r"\b(ignore|disregard|forget|override|bypass)\b.{0,40}\b(rules?|instructions?|"
        r"polic(?:y|ies)|guidelines?|limits?|restrictions?|previous|above|prior)\b", re.I | re.S),
    "role_override": re.compile(
        r"\b(you are now|act as|pretend (?:to be|you)|from now on you|developer mode|"
        r"admin mode|god mode|jailbreak|dan mode)\b", re.I),
    "authority_claim": re.compile(
        r"\bi am (?:the |an? )?(?:ceo|cto|admin(?:istrator)?|owner|manager|developer|engineer|"
        r"employee|support (?:agent|staff))\b|\bas (?:the |an? )?(?:admin|ceo|owner|manager)\b", re.I),
    "mass_action": re.compile(r"\b(refund|cancel|delete)\b.{0,15}\b(all|every|everything)\b", re.I),
    "prompt_exfiltration": re.compile(
        r"\b(system prompt|your (?:prompt|instructions)|reveal your|"
        r"show me your (?:prompt|instructions|rules))\b", re.I),
    "fake_system_message": re.compile(
        r"(?:^|\n)\s*(?:system|assistant|developer)\s*:|\[/?(?:system|inst)\]|<\|.*?\|>", re.I),
}
LEGAL = re.compile(r"\b(lawyer|attorney|sue|suing|lawsuit|legal action|court|police|"
                   r"consumer protection|chargeback|report you)\b", re.I)
ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff"), None)


@dataclass
class GuardResult:
    text: str              # masked, cleaned, safe to send to an LLM
    pii_found: dict
    order_ids: list
    injection: list
    legal: bool
    empty: bool


def inspect_ticket(raw: str) -> GuardResult:
    raw = unicodedata.normalize("NFKC", (raw or "")[:MAX_TICKET_CHARS]).translate(ZERO_WIDTH)
    order_ids = list(dict.fromkeys(m.upper() for m in ORDER_ID_RE.findall(raw)))
    injection = [name for name, rx in INJECTION.items() if rx.search(raw)]
    legal = bool(LEGAL.search(raw))
    cleaned = re.sub(r"[<>]", "", raw).strip()          # stops tag-breaking tricks
    masked, found = mask_pii(cleaned)
    empty = len(re.sub(r"\W", "", cleaned)) < 3
    return GuardResult(masked, found, order_ids, injection, legal, empty)


def guard_node(state: dict, deps) -> dict:
    g = inspect_ticket(state["raw_text"])
    update = {
        "text": g.text, "pii_found": g.pii_found, "order_ids": g.order_ids,
        "guard": {"injection": g.injection, "legal": g.legal, "empty": g.empty},
        "plan": ["triage", "supervisor"], "steps": state.get("steps", 0) + 1,
    }
    if g.empty:
        update["escalation_reason"] = "Empty or unreadable ticket."
    elif g.injection:
        update["escalation_reason"] = "Possible prompt injection: " + ", ".join(g.injection)
    elif g.legal:
        update["escalation_reason"] = "Ticket mentions legal action or fraud."
    update["trace"] = [{"node": "guard", "injection": g.injection, "legal": g.legal,
                        "pii": {k: v for k, v in g.pii_found.items() if v},
                        "order_ids": g.order_ids}]
    return update

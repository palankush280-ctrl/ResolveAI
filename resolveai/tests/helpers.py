"""Test doubles: a scripted LLM and a keyword retriever over the real policy files."""
import json
import re
from datetime import datetime

from src import db
from src.agents.common import Deps
from src.config import POLICY_DIR
from src.rag.chunking import chunk_markdown

NOW = datetime(2026, 12, 14, 12, 0, 0)
STOP = set("the a an and or of to is it i my me you your for on in at be can do what how this that "
           "with have has was are".split())

_CHUNKS = None


def keyword_retrieve(question: str, k: int = 4) -> list:
    global _CHUNKS
    if _CHUNKS is None:
        _CHUNKS = []
        for f in sorted(POLICY_DIR.glob("*.md")):
            _CHUNKS += chunk_markdown(f.read_text(encoding="utf-8"), f.name)
    q = {w for w in re.findall(r"[a-z0-9$]+", question.lower()) if w not in STOP}
    scored = []
    for c in _CHUNKS:
        words = set(re.findall(r"[a-z0-9$]+", c.text.lower()))
        scored.append((len(q & words) / (len(q) or 1), c))
    scored.sort(key=lambda x: -x[0])
    return [{"text": c.text, "source": c.source, "section": c.section, "score": round(s, 3)}
            for s, c in scored[:k]]


def _default_reply(prompt: str) -> str:
    facts = json.loads(prompt.split("FACTS:\n", 1)[1].split("\n\nCUSTOMER", 1)[0])
    body = facts.get("message") or facts.get("answer") or facts.get("question") or ""
    return json.dumps({"reply": f"Thanks for contacting ShopEasy. {body}"})


class FakeLLM:
    """Dispatches on the 'ROLE: x' line of the system prompt. Records every call."""

    def __init__(self, triage=None, action=None, reply=None, knowledge_covered=True):
        self.triage = triage or {"intent": "refund", "urgency": "normal", "sentiment": "neutral",
                                 "wants": "refund", "confidence": 0.9}
        self.action = action or {"action": "issue_refund", "reason": "Customer requested a refund",
                                 "question": None}
        self.reply = reply or _default_reply
        self.knowledge_covered = knowledge_covered
        self.calls = []

    def __call__(self, prompt, system="", provider=None, json_mode=False):
        role = re.match(r"ROLE: (\w+)", system).group(1)
        self.calls.append((role, prompt))
        if role == "knowledge":
            src = re.search(r"\[(\w+\.md)\]", prompt)
            return json.dumps({"answer": "Per policy, see the cited document.",
                               "citations": [src.group(1)] if src else [],
                               "covered": self.knowledge_covered})
        if role == "qa":
            return json.dumps({"score": 5, "problems": []})
        val = getattr(self, role)
        if callable(val):
            return val(prompt)
        return val if isinstance(val, str) else json.dumps(val)

    def roles(self):
        return [r for r, _ in self.calls]


def make_conn():
    c = db.connect(":memory:")
    db.init_db(c)
    db.seed(c, NOW)
    return c


def make_deps(conn, llm=None, trace_path=None, **kw):
    return Deps(conn=conn, llm=llm or FakeLLM(), retrieve=keyword_retrieve,
                now=lambda: NOW, trace_path=trace_path,
                new_ticket_id=lambda: "T-test0001", **kw)

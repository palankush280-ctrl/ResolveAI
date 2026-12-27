"""Shared types: the graph state, the dependency bundle, and limits."""
import operator
import os
import sqlite3
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Annotated, Callable, TypedDict

from src.config import ROOT

MAX_STEPS = 14                      # hard cap on node executions per ticket
TRACE_PATH = Path(os.getenv("TRACE_PATH", ROOT / "logs" / "traces.jsonl"))


class TicketState(TypedDict, total=False):
    ticket_id: str
    customer_email: str             # TRUSTED: comes from the caller, never from an LLM
    raw_text: str
    text: str                       # masked + cleaned: the only text LLMs ever see
    pii_found: dict
    order_ids: list
    guard: dict
    triage: dict
    policy: dict
    action: dict
    reply: str
    reply_attempts: int
    qa: dict
    status: str
    escalation_reason: str
    steps: int
    plan: list
    trace: Annotated[list, operator.add]


@dataclass
class Deps:
    """Everything the agents need, injected so tests can swap in fakes."""
    conn: sqlite3.Connection
    llm: Callable[..., str]
    retrieve: Callable[[str], list]
    now: Callable[[], datetime] = datetime.now
    qa_llm: bool = False            # optional LLM scoring on top of rule checks
    trace_path: Path | None = None
    new_ticket_id: Callable[[], str] = field(default=lambda: "T-" + uuid.uuid4().hex[:8])


def default_deps(conn, trace_path: Path | None = TRACE_PATH) -> Deps:
    from src.llm import llm                       # imported lazily: needs API keys
    from src.rag.retriever import retrieve        # imported lazily: needs the index
    return Deps(conn=conn, llm=llm, retrieve=retrieve, trace_path=trace_path)


def advance(state: dict) -> list:
    return (state.get("plan") or [])[1:]

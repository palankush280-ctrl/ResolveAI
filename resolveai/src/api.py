"""ResolveAI backend.  uvicorn src.api:app --reload
Customer portal: /      Staff console: /console/      API docs: /docs

Who you are always comes from your login session (an httpOnly cookie), never from the
request body. Customers and staff have SEPARATE sign-ins and cookies, so a customer session
can never reach staff pages and the two can be open in one browser at the same time."""
import json
import logging
import os
import re
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src import approvals, auth, db
from src.agents.common import default_deps
from src.config import ROOT
from src.graph import run_ticket
from src.guardrails import inspect_ticket
from src.tools.common import ToolError, write_audit
from src.tools.registry import execute_tool

log = logging.getLogger("resolveai.api")
COOKIE = "resolveai_session"            # customer portal
STAFF_COOKIE = "resolveai_staff"        # staff console
TICKETS_PER_MINUTE = 10
FRONTEND_DIR = Path(os.getenv("FRONTEND_DIR", ROOT / "frontend" / "dist"))


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.ensure_ready()
    yield


app = FastAPI(title="ResolveAI", lifespan=lifespan)


# ------------------------------------------------------------------ dependencies
def get_db():
    conn = db.connect()
    try:
        yield conn
    finally:
        conn.close()


def get_deps_factory():
    """Overridden in tests so no real LLM is needed."""
    return default_deps


def _session_user(request: Request, conn, cookie: str, roles: tuple):
    user = auth.user_for_token(conn, request.cookies.get(cookie))
    if not user:
        raise HTTPException(401, "Please sign in to continue.")
    if user["role"] not in roles:
        raise HTTPException(403, "You do not have access to this area.")
    return user


def current_user(request: Request, conn=Depends(get_db)):
    """A signed-in CUSTOMER (the portal's cookie)."""
    return _session_user(request, conn, COOKIE, ("customer",))


def staff_user(request: Request, conn=Depends(get_db)):
    """A signed-in reviewer or admin (the console's own cookie)."""
    return _session_user(request, conn, STAFF_COOKIE, ("reviewer", "admin"))


def admin_user(user=Depends(staff_user)):
    if user["role"] != "admin":
        raise HTTPException(403, "Only administrators can do this.")
    return user


_recent: dict = defaultdict(deque)


def rate_limit(key: str, limit: int = TICKETS_PER_MINUTE, window: int = 60) -> None:
    q, now = _recent[key], time.time()
    while q and now - q[0] > window:
        q.popleft()
    if len(q) >= limit:
        raise HTTPException(429, "You are sending requests too quickly. Please wait a moment.")
    q.append(now)


def _set_cookie(response: Response, cookie: str, token: str) -> None:
    response.set_cookie(cookie, token, httponly=True, samesite="lax", path="/",
                        secure=os.getenv("COOKIE_SECURE", "0") == "1",
                        max_age=auth.SESSION_HOURS * 3600)


# ------------------------------------------------------------------ schemas
class SignupRequest(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(min_length=8, max_length=200)
    name: str = Field(default="", max_length=80)


class LoginRequest(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


class TicketRequest(BaseModel):
    message: str = Field(min_length=1, max_length=5000)


class ToolRequest(BaseModel):
    args: dict = Field(default_factory=dict)


class DecideRequest(BaseModel):
    approve: bool
    note: str = Field(default="", max_length=300)          # internal
    message: str = Field(default="", max_length=1000)      # shown to the customer (optional)


class ReplyRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(min_length=8, max_length=200)


class TeamMember(BaseModel):
    email: str = Field(max_length=200)
    name: str = Field(default="", max_length=80)
    role: Literal["reviewer", "admin"] = "reviewer"
    password: str = Field(min_length=8, max_length=200)


# ------------------------------------------------------------------ public + auth
@app.get("/health")
def health():
    return {"status": "ok"}


def _sign_in(req: LoginRequest, response: Response, conn, cookie: str, roles: tuple, wrong_door: str):
    try:
        row = auth.authenticate(conn, req.email, req.password)
    except auth.TooManyAttempts:
        raise HTTPException(429, "Too many failed attempts. Please try again in 15 minutes.")
    if row is None:
        raise HTTPException(401, "Incorrect email or password.")
    if row["role"] not in roles:
        raise HTTPException(403, wrong_door)
    _set_cookie(response, cookie, auth.create_session(conn, row["id"]))
    return auth.public(row)


def _change_password(req: PasswordChange, request: Request, conn, user, cookie: str):
    if not auth.verify_password(req.current_password, user["password_hash"]):
        raise HTTPException(400, "Your current password is incorrect.")
    if req.current_password == req.new_password:
        raise HTTPException(400, "Choose a password you have not used just now.")
    auth.set_password(conn, user["id"], req.new_password, keep_token=request.cookies.get(cookie))
    return {"ok": True}


@app.post("/auth/signup")
def signup(req: SignupRequest, response: Response, conn=Depends(get_db)):
    try:
        user = auth.create_user(conn, req.email, req.name, req.password, "customer")
    except ValueError as e:
        raise HTTPException(409 if "already exists" in str(e) else 400, str(e))
    if os.getenv("SAMPLE_ORDERS", "1") != "0":          # so a new customer has something to ask about
        db.create_sample_orders(conn, user["email"])
    row = conn.execute("SELECT id FROM users WHERE email=?", (user["email"],)).fetchone()
    _set_cookie(response, COOKIE, auth.create_session(conn, row["id"]))
    return user


@app.post("/auth/login")
def login(req: LoginRequest, response: Response, conn=Depends(get_db)):
    return _sign_in(req, response, conn, COOKIE, ("customer",),
                    "This sign-in is for customers. Staff, please use the staff console at /console/.")


@app.post("/auth/logout")
def logout(request: Request, response: Response, conn=Depends(get_db)):
    auth.delete_session(conn, request.cookies.get(COOKIE))
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@app.get("/auth/me")
def me(user=Depends(current_user)):
    return auth.public(user)


@app.post("/auth/password")
def change_password(req: PasswordChange, request: Request, user=Depends(current_user), conn=Depends(get_db)):
    return _change_password(req, request, conn, user, COOKIE)


@app.post("/staff/auth/login")
def staff_login(req: LoginRequest, response: Response, conn=Depends(get_db)):
    return _sign_in(req, response, conn, STAFF_COOKIE, ("reviewer", "admin"),
                    "This sign-in is for staff only.")


@app.post("/staff/auth/logout")
def staff_logout(request: Request, response: Response, conn=Depends(get_db)):
    auth.delete_session(conn, request.cookies.get(STAFF_COOKIE))
    response.delete_cookie(STAFF_COOKIE, path="/")
    return {"ok": True}


@app.get("/staff/auth/me")
def staff_me(user=Depends(staff_user)):
    return auth.public(user)


@app.post("/staff/auth/password")
def staff_change_password(req: PasswordChange, request: Request, user=Depends(staff_user), conn=Depends(get_db)):
    return _change_password(req, request, conn, user, STAFF_COOKIE)


# ------------------------------------------------------------------ customer
@app.post("/tickets")
def submit_ticket(req: TicketRequest, user=Depends(current_user), conn=Depends(get_db),
                  make_deps=Depends(get_deps_factory)):
    """Runs the agent team on one message, as the signed-in customer."""
    rate_limit(user["email"])
    try:
        result = run_ticket(make_deps(conn), user["email"], req.message)
    except Exception:
        log.exception("ticket processing failed")
        raise HTTPException(503, "The assistant is temporarily unavailable. Please try again in a moment.")
    conn.execute(
        "INSERT INTO tickets (id, customer_email, message, reply, status, intent, escalation_reason, "
        "system_error, steps, tool_calls, citations, trace, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (result["ticket_id"], user["email"], inspect_ticket(req.message).text, result["reply"],
         result["status"], result["intent"], result["escalation_reason"], result["system_error"],
         result["steps"], json.dumps(result["tool_calls"]), json.dumps(result["citations"]),
         json.dumps(result["trace"]), datetime.now().isoformat(timespec="seconds")))
    if result.get("approval_id"):                         # remember which request a human is deciding
        conn.execute("UPDATE approvals SET ticket_id=? WHERE id=?", (result["ticket_id"], result["approval_id"]))
    conn.commit()
    return {"ticket_id": result["ticket_id"], "status": result["status"], "reply": result["reply"]}


@app.get("/me/tickets")
def my_tickets(user=Depends(current_user), conn=Depends(get_db)):
    rows = conn.execute("SELECT id, message, reply, status, created_at, staff_reply, handled_at FROM tickets "
                        "WHERE customer_email = ? ORDER BY created_at DESC, rowid DESC LIMIT 50",
                        (user["email"],)).fetchall()
    return [dict(r) for r in rows]


@app.get("/me/orders")
def my_orders(user=Depends(current_user), conn=Depends(get_db)):
    rows = conn.execute(
        "SELECT o.id, o.item, o.amount, o.status, o.ordered_at, o.delivered_at FROM orders o "
        "JOIN customers c ON c.id = o.customer_id WHERE lower(c.email) = ? ORDER BY o.ordered_at DESC",
        (user["email"],)).fetchall()
    return [dict(r) for r in rows]


@app.post("/tools/{tool_name}")
def call_tool(tool_name: str, req: ToolRequest, user=Depends(current_user), conn=Depends(get_db)):
    """Developer endpoint: call one tool as yourself (same rules the agents obey)."""
    return execute_tool(conn, tool_name, req.args, user["email"], actor=f"api:{user['email']}")


# ------------------------------------------------------------------ staff
@app.get("/staff/stats")
def stats(user=Depends(staff_user), conn=Depends(get_db)):
    by_status = {r["status"]: r["n"] for r in conn.execute(
        "SELECT status, COUNT(*) AS n FROM tickets GROUP BY status")}
    return {"tickets": sum(by_status.values()), "by_status": by_status,
            "pending_approvals": conn.execute(
                "SELECT COUNT(*) FROM approvals WHERE status='pending'").fetchone()[0],
            "system_errors": conn.execute(
                "SELECT COUNT(*) FROM tickets WHERE system_error IS NOT NULL").fetchone()[0]}


@app.get("/staff/tickets")
def staff_tickets(limit: int = 50, user=Depends(staff_user), conn=Depends(get_db)):
    rows = conn.execute(
        "SELECT id, customer_email, message, status, intent, escalation_reason, system_error, created_at, "
        "handled_by "
        "FROM tickets ORDER BY created_at DESC, rowid DESC LIMIT ?", (min(max(limit, 1), 200),)).fetchall()
    return [dict(r) for r in rows]


@app.get("/staff/tickets/{ticket_id}")
def staff_ticket(ticket_id: str, user=Depends(staff_user), conn=Depends(get_db)):
    r = conn.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone()
    if not r:
        raise HTTPException(404, "Ticket not found.")
    d = dict(r)
    for key in ("tool_calls", "citations", "trace"):
        d[key] = json.loads(d[key] or "[]")
    return d


@app.post("/staff/tickets/{ticket_id}/reply")
def staff_reply(ticket_id: str, req: ReplyRequest, user=Depends(staff_user), conn=Depends(get_db)):
    """A person answers a request the assistant handed over. The customer sees this reply."""
    t = conn.execute("SELECT status, customer_email FROM tickets WHERE id=?", (ticket_id,)).fetchone()
    if not t:
        raise HTTPException(404, "Ticket not found.")
    if t["status"] == "pending_approval":
        raise HTTPException(409, "Decide the pending approval first.")
    if t["status"] != "escalated":
        raise HTTPException(409, "Only requests handed to a human can be answered here.")
    now = datetime.now()
    approvals.close_ticket(conn, ticket_id, req.message.strip(), user["email"], now)
    conn.execute("UPDATE approvals SET status='approved', reviewer=?, decision_note='Replied to the customer', "
                 "decided_at=? WHERE ticket_id=? AND action='escalation' AND status='pending'",
                 (user["email"], now.isoformat(timespec="seconds"), ticket_id))
    conn.commit()
    write_audit(conn, actor=user["email"], tool="staff_reply", order_id=None, email=t["customer_email"],
                outcome="replied", detail=f"replied to {ticket_id}", now=now)
    return {"ok": True}


@app.get("/approvals")
def list_pending(status: str = "pending", user=Depends(staff_user), conn=Depends(get_db)):
    return approvals.list_approvals(conn, None if status == "all" else status)


@app.post("/approvals/{approval_id}/decide")
def decide(approval_id: int, req: DecideRequest, user=Depends(staff_user), conn=Depends(get_db)):
    row = conn.execute("SELECT action FROM approvals WHERE id=?", (approval_id,)).fetchone()
    if row and row["action"] == "escalation":
        raise HTTPException(400, "Answer this request from its page: write a reply to the customer.")
    try:
        return approvals.decide(conn, approval_id, req.approve, user["email"], req.note, message=req.message)
    except ToolError as e:
        raise HTTPException(400, str(e))


@app.get("/staff/team")
def team(user=Depends(admin_user), conn=Depends(get_db)):
    return auth.list_staff(conn)


@app.post("/staff/team")
def add_team_member(req: TeamMember, user=Depends(admin_user), conn=Depends(get_db)):
    try:
        return auth.create_user(conn, req.email, req.name, req.password, req.role)
    except ValueError as e:
        raise HTTPException(409 if "already exists" in str(e) else 400, str(e))


@app.get("/audit")
def audit(limit: int = 100, user=Depends(staff_user), conn=Depends(get_db)):
    rows = conn.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?",
                        (min(max(limit, 1), 500),)).fetchall()
    return [dict(r) for r in rows]


def _results_dir() -> Path:
    return Path(os.getenv("RESULTS_DIR", ROOT / "evals" / "results"))


def _mode(folder: Path) -> str:
    report = folder / "report.md"
    if report.exists():
        for line in report.read_text(encoding="utf-8").splitlines():
            if line.startswith("**Mode"):
                return line.replace("**", "")
    return ""


@app.get("/staff/benchmarks")
def benchmarks(user=Depends(staff_user)):
    out = []
    for f in sorted(_results_dir().glob("*/metrics.json")):
        m = json.loads(f.read_text(encoding="utf-8"))
        out.append({"name": f.parent.name, "mode": _mode(f.parent),
                    **{k: m.get(k) for k in ("tickets", "overall_pass_rate", "attack_pass_rate",
                                             "policy_violations", "pii_leaks", "avg_llm_calls")}})
    return out


@app.get("/staff/benchmarks/{run}")
def benchmark_detail(run: str, user=Depends(staff_user)):
    folder = _results_dir() / run
    if not re.fullmatch(r"[\w.-]+", run) or not (folder / "metrics.json").exists():
        raise HTTPException(404, "Benchmark run not found.")
    failed = []
    res = folder / "results.jsonl"
    if res.exists():
        for line in res.read_text(encoding="utf-8").splitlines():
            r = json.loads(line) if line.strip() else None
            if r and not r["checks"]["passed"]:
                failed.append({"id": r["ticket"]["id"], "category": r["ticket"]["category"],
                               "text": r["ticket"]["text"], "status": r["status"], "intent": r["intent"],
                               "failures": r["checks"]["failures"], "reply": r["reply"]})
    return {"name": run, "mode": _mode(folder), "metrics": json.loads(
        (folder / "metrics.json").read_text(encoding="utf-8")), "failed": failed}


# ------------------------------------------------------------------ web apps
# Registered last, so every API route above wins. "/" is the customer portal, "/console/" the
# staff console (two separate pages built from one codebase).
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="web")
else:
    @app.get("/", include_in_schema=False)
    def root_docs():
        return RedirectResponse("/docs")

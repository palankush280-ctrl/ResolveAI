"""Accounts, password hashing and sessions.
- Passwords: scrypt with a random salt (standard library), never stored in plain text.
- Sessions: a random token in an httpOnly cookie; only the token's SHA-256 is stored, so a
  leaked database cannot be replayed. Logging out deletes the row.
- Brute force: 5 wrong passwords per email locks logins for 15 minutes (in memory)."""
import hashlib
import hmac
import logging
import os
import re
import secrets
import sqlite3
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta

log = logging.getLogger("resolveai.auth")

SESSION_HOURS = 8
MAX_FAILED = 5
LOCK_SECONDS = 15 * 60
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
STAFF = [("admin@resolveai.test", "Support Admin", "admin"),
         ("reviewer@resolveai.test", "Support Reviewer", "reviewer")]
DEFAULT_STAFF_PASSWORD = "ChangeMe123!"

_failures: dict = defaultdict(deque)


class TooManyAttempts(Exception):
    pass


def _cost() -> int:
    return int(os.getenv("SCRYPT_N", 2 ** 14))        # tests lower this for speed


def hash_password(password: str, salt: bytes | None = None, n: int | None = None) -> str:
    n, salt = n or _cost(), salt or secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=n, r=8, p=1, dklen=32)
    return f"scrypt${n}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, salt, dk = stored.split("$")
        if scheme != "scrypt":
            return False
        test = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=8, p=1, dklen=32)
        return hmac.compare_digest(test.hex(), dk)
    except Exception:
        return False


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def public(user) -> dict:
    return {"email": user["email"], "name": user["name"], "role": user["role"]}


def create_user(conn, email: str, name: str, password: str, role: str = "customer") -> dict:
    email = normalize_email(email)
    if not EMAIL_RE.match(email):
        raise ValueError("Enter a valid email address.")
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters.")
    name = (name or "").strip() or email.split("@")[0].replace(".", " ").title()
    try:
        conn.execute("INSERT INTO users (email, name, password_hash, role, created_at) VALUES (?,?,?,?,?)",
                     (email, name, hash_password(password), role, datetime.now().isoformat(timespec="seconds")))
    except sqlite3.IntegrityError:
        raise ValueError("An account with this email already exists.")
    if role == "customer":                  # the shop needs a customer record to attach orders to
        conn.execute("INSERT OR IGNORE INTO customers (name, email) VALUES (?,?)", (name, email))
    conn.commit()
    return public(conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone())


def _check_lock(email: str) -> None:
    q, now = _failures[email], time.time()
    while q and now - q[0] > LOCK_SECONDS:
        q.popleft()
    if len(q) >= MAX_FAILED:
        raise TooManyAttempts()


def reset_lockouts() -> None:
    _failures.clear()


_DUMMY = None


def authenticate(conn, email: str, password: str):
    """Returns the user row or None. Unknown email and wrong password look identical,
    including in timing, so the form cannot be used to discover which emails have accounts."""
    global _DUMMY
    email = normalize_email(email)
    _check_lock(email)
    row = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if row is None:
        _DUMMY = _DUMMY or hash_password("not-a-real-password")
        verify_password(password, _DUMMY)
        ok = False
    else:
        ok = verify_password(password, row["password_hash"])
    if not ok:
        _failures[email].append(time.time())
        return None
    _failures.pop(email, None)
    return row


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(conn, user_id: int, now: datetime | None = None) -> str:
    now = now or datetime.now()
    token = secrets.token_urlsafe(32)
    conn.execute("DELETE FROM sessions WHERE expires_at < ?", (now.isoformat(timespec="seconds"),))
    conn.execute("INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES (?,?,?,?)",
                 (_digest(token), user_id, now.isoformat(timespec="seconds"),
                  (now + timedelta(hours=SESSION_HOURS)).isoformat(timespec="seconds")))
    conn.commit()
    return token


def user_for_token(conn, token: str | None, now: datetime | None = None):
    if not token:
        return None
    now = now or datetime.now()
    return conn.execute(
        "SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id "
        "WHERE s.token_hash = ? AND s.expires_at > ?",
        (_digest(token), now.isoformat(timespec="seconds"))).fetchone()


def delete_session(conn, token: str | None) -> None:
    if token:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_digest(token),))
        conn.commit()


def seed_users(conn) -> None:
    """Staff accounts (always). Demo customer logins only when DEMO_MODE=1."""
    staff_password = os.getenv("STAFF_PASSWORD") or DEFAULT_STAFF_PASSWORD   # empty counts as unset
    if staff_password == DEFAULT_STAFF_PASSWORD:
        log.warning("STAFF_PASSWORD is not set: staff accounts use the default password. "
                    "Set STAFF_PASSWORD in .env before sharing this anywhere.")
    for email, name, role in STAFF:
        if not conn.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            create_user(conn, email, name, staff_password, role)
    # Earlier versions named these accounts just "Admin" and "Reviewer", which repeated the role
    # in the header. Rename them, but only if nobody has set a name of their own.
    for email, (old, new) in {"admin@resolveai.test": ("Admin", "Support Admin"),
                              "reviewer@resolveai.test": ("Reviewer", "Support Reviewer")}.items():
        conn.execute("UPDATE users SET name=? WHERE email=? AND name=?", (new, email, old))
    conn.commit()
    if os.getenv("DEMO_MODE", "0") != "1":      # demo customer logins only on request
        return
    demo_password = os.getenv("DEMO_PASSWORD") or "demo1234"
    for c in conn.execute("SELECT name, email FROM customers").fetchall():
        if not conn.execute("SELECT 1 FROM users WHERE email=?", (c["email"].lower(),)).fetchone():
            create_user(conn, c["email"], c["name"], demo_password, "customer")


def set_password(conn, user_id: int, new_password: str, keep_token: str | None = None) -> None:
    """Changes a password and signs the account out everywhere except the current session."""
    if len(new_password) < 8:
        raise ValueError("Password must be at least 8 characters.")
    conn.execute("UPDATE users SET password_hash=? WHERE id=?", (hash_password(new_password), user_id))
    if keep_token:
        conn.execute("DELETE FROM sessions WHERE user_id=? AND token_hash != ?", (user_id, _digest(keep_token)))
    else:
        conn.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
    conn.commit()


def list_staff(conn) -> list:
    rows = conn.execute("SELECT email, name, role, created_at FROM users "
                        "WHERE role != 'customer' ORDER BY role, email").fetchall()
    return [dict(r) for r in rows]

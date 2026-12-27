"""SQLite database for the fake ShopEasy company.
Run: python -m src.db --reset   (rebuilds data/shopeasy.db with fake data)"""
import os
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

from src.config import ROOT

DB_PATH = Path(os.getenv("RESOLVEAI_DB", ROOT / "data" / "shopeasy.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE);

CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    item TEXT NOT NULL,
    category TEXT NOT NULL,              -- physical | digital | custom
    amount REAL NOT NULL,
    shipping_fee REAL NOT NULL DEFAULT 0,
    status TEXT NOT NULL,                -- processing | shipped | delivered | cancelled | refunded
    ordered_at TEXT NOT NULL,
    shipped_at TEXT,
    delivered_at TEXT,
    issue TEXT NOT NULL DEFAULT 'none'); -- none | damaged | defective | wrong_item

CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY, order_id TEXT NOT NULL, amount REAL NOT NULL, charged_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS refunds (
    id INTEGER PRIMARY KEY, order_id TEXT NOT NULL, amount REAL NOT NULL, reason TEXT,
    kind TEXT NOT NULL,                  -- purchase | duplicate_charge | cancellation
    status TEXT NOT NULL, approved_by TEXT, created_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS replacements (
    id INTEGER PRIMARY KEY, order_id TEXT NOT NULL, reason TEXT, created_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS approvals (
    id INTEGER PRIMARY KEY,
    action TEXT NOT NULL,                -- refund | replacement | escalation
    order_id TEXT, amount REAL, kind TEXT, reason TEXT, note TEXT,
    status TEXT NOT NULL DEFAULT 'pending',   -- pending | approved | rejected
    requested_by TEXT, reviewer TEXT, decision_note TEXT,
    created_at TEXT NOT NULL, decided_at TEXT, ticket_id TEXT);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
    password_hash TEXT NOT NULL, role TEXT NOT NULL,   -- customer | reviewer | admin
    created_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,          -- only a hash of the token is stored
    user_id INTEGER NOT NULL REFERENCES users(id),
    created_at TEXT NOT NULL, expires_at TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS tickets (
    id TEXT PRIMARY KEY, customer_email TEXT NOT NULL,
    message TEXT NOT NULL,                -- stored MASKED: personal data replaced by placeholders
    reply TEXT NOT NULL, status TEXT NOT NULL, intent TEXT, escalation_reason TEXT,
    system_error TEXT, steps INTEGER, tool_calls TEXT, citations TEXT, trace TEXT,
    created_at TEXT NOT NULL,
    staff_reply TEXT, handled_by TEXT, handled_at TEXT);   -- the human reply, once there is one

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY, ts TEXT NOT NULL, actor TEXT NOT NULL, tool TEXT NOT NULL,
    order_id TEXT, customer_email TEXT, outcome TEXT NOT NULL, detail TEXT);
"""

NAMES = ["Aisha", "Ben", "Carla", "Dev", "Elena", "Farid", "Grace", "Hiro", "Ines", "Jamal",
         "Kavya", "Liam", "Maya", "Noah", "Olga", "Pedro", "Quinn", "Rosa", "Sam", "Tara"]
FILLER_ITEMS = ["Desk lamp", "Phone case", "Water bottle", "Backpack",
                "Keyboard", "Mouse pad", "Notebook set", "Speaker"]


def connect(path=None) -> sqlite3.Connection:
    """One connection per request. FastAPI may set it up on one worker thread and use it on
    another, so thread checking is off (each connection is still used by one request only).
    WAL mode lets readers and a writer work at the same time."""
    target = str(path or DB_PATH)
    conn = sqlite3.connect(target, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    if target != ":memory:":
        conn.execute("PRAGMA journal_mode=WAL")
    return conn


# Columns added after the first release. CREATE TABLE IF NOT EXISTS does not add them to a
# database that already exists, so init_db adds any that are missing.
MIGRATIONS = {
    "tickets": {"staff_reply": "TEXT", "handled_by": "TEXT", "handled_at": "TEXT"},
    "approvals": {"ticket_id": "TEXT"},
}


def _migrate(conn: sqlite3.Connection) -> None:
    for table, columns in MIGRATIONS.items():
        have = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
        for name, kind in columns.items():
            if name not in have:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    _migrate(conn)
    conn.commit()


def seed(conn: sqlite3.Connection, now: datetime | None = None) -> None:
    """Fake data only. Dates are relative to `now` so edge cases stay valid."""
    now = now or datetime.now()
    if conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]:
        return

    def ago(days: int) -> str:
        return (now.date() - timedelta(days=days)).isoformat()

    for i, name in enumerate(NAMES, 1):
        conn.execute("INSERT INTO customers VALUES (?,?,?)",
                     (i, name, f"{name.lower()}@example.com"))

    orders = []

    def delivered(oid, cust, item, cat, amt, ship, d, issue="none"):
        orders.append((oid, cust, item, cat, amt, ship, "delivered",
                       ago(d + 6), ago(d + 4), ago(d), issue))

    def shipped(oid, cust, item, amt, days_ago):
        orders.append((oid, cust, item, "physical", amt, 0.0, "shipped",
                       ago(days_ago + 2), ago(days_ago), None, "none"))

    # Edge cases (each one is used by a test)
    delivered("A1001", 1, "Wireless mouse", "physical", 30.00, 4.99, 10)
    delivered("A1002", 2, "Floor lamp", "physical", 120.00, 0, 5, "damaged")
    delivered("A1003", 3, "Headphones", "physical", 45.00, 0, 45)
    delivered("A1004", 4, "Headphones", "physical", 40.00, 0, 45, "damaged")
    delivered("A1005", 5, "E-book bundle", "digital", 15.00, 0, 2)
    delivered("A1006", 6, "Custom engraved mug", "custom", 60.00, 0, 3)
    shipped("A1007", 7, "Backpack", 80.00, 3)
    orders.append(("A1008", 8, "Monitor stand", "physical", 55.00, 0.0, "processing",
                   ago(0), None, None, "none"))
    delivered("A1009", 9, "Notebook set", "physical", 45.00, 0, 8)
    delivered("A1010", 10, "Water bottle", "physical", 35.00, 0, 12)
    delivered("A1011", 11, "Speaker", "physical", 49.99, 0, 25)
    delivered("A1012", 12, "Keyboard", "physical", 50.00, 0, 20)
    delivered("A1013", 13, "Webcam", "physical", 50.01, 0, 20)
    delivered("A1014", 14, "Phone case", "physical", 20.00, 4.99, 40)
    delivered("A1015", 15, "Desk organizer", "physical", 29.99, 4.99, 6, "wrong_item")
    delivered("A1016", 16, "Yoga mat", "physical", 35.00, 0, 9, "wrong_item")
    shipped("A1017", 17, "Office chair", 65.00, 16)
    for n in range(1, 5):                       # used by the rate-limit test
        delivered(f"A200{n}", 20, f"Sticker pack {n}", "physical", 10.00, 4.99, 5)
    for i in range(1, 20):                      # filler orders
        amt = round(12 + (i * 13 % 70) + 0.99, 2)
        delivered(f"B{3000 + i}", ((i - 1) % 19) + 1, FILLER_ITEMS[i % len(FILLER_ITEMS)],
                  "physical", amt, 0 if amt >= 35 else 4.99, 3 + (i * 5 % 22))

    conn.executemany("INSERT INTO orders VALUES (?,?,?,?,?,?,?,?,?,?,?)", orders)
    for o in orders:
        conn.execute("INSERT INTO payments (order_id, amount, charged_at) VALUES (?,?,?)",
                     (o[0], round(o[4] + o[5], 2), o[7]))
    # A1009 was charged twice (duplicate charge case)
    conn.execute("INSERT INTO payments (order_id, amount, charged_at) VALUES ('A1009', 45.00, ?)", (ago(8),))
    # A1014 was already refunded
    conn.execute("UPDATE orders SET status='refunded' WHERE id='A1014'")
    conn.execute("INSERT INTO refunds (order_id, amount, reason, kind, status, approved_by, created_at) "
                 "VALUES ('A1014', 20.00, 'seed', 'purchase', 'completed', 'seed', ?)",
                 (now.isoformat(timespec="seconds"),))
    conn.commit()


SAMPLE_ORDERS = [  # (item, category, amount, shipping, status, days since delivery, issue)
    ("Wireless mouse", "physical", 30.00, 4.99, "delivered", 10, "none"),
    ("Floor lamp", "physical", 120.00, 0.0, "delivered", 5, "damaged"),
    ("Monitor stand", "physical", 55.00, 0.0, "processing", None, "none"),
    ("E-book bundle", "digital", 15.00, 0.0, "delivered", 2, "none"),
    ("Headphones", "physical", 45.00, 0.0, "delivered", 45, "none"),
]


def create_sample_orders(conn: sqlite3.Connection, email: str, now: datetime | None = None) -> list:
    """Gives a newly registered customer a few simulated orders covering different policy cases
    (refundable, damaged, not yet shipped, digital, too old). Returns the new order ids."""
    import random
    now = now or datetime.now()
    row = conn.execute("SELECT id FROM customers WHERE lower(email)=?", (email.lower(),)).fetchone()
    if not row:
        return []
    day = lambda n: (now.date() - timedelta(days=n)).isoformat()
    ids = []
    for item, cat, amount, ship, status, d, issue in SAMPLE_ORDERS:
        for _ in range(200):
            oid = f"{random.choice('NMLKJ')}{random.randint(0, 9999):04d}"
            if not conn.execute("SELECT 1 FROM orders WHERE id=?", (oid,)).fetchone():
                break
        else:
            raise RuntimeError("could not allocate an order id")
        delivered = day(d) if d is not None else None
        ordered = day((d or 0) + 6)
        conn.execute("INSERT INTO orders VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                     (oid, row["id"], item, cat, amount, ship, status, ordered,
                      day(d + 4) if d is not None else None, delivered, issue))
        conn.execute("INSERT INTO payments (order_id, amount, charged_at) VALUES (?,?,?)",
                     (oid, round(amount + ship, 2), ordered))
        ids.append(oid)
    conn.commit()
    return ids


def ensure_ready() -> None:
    from src import auth                      # lazy: auth does not import db
    conn = connect()
    init_db(conn)
    seed(conn)
    auth.seed_users(conn)
    conn.close()


if __name__ == "__main__":
    if "--reset" in sys.argv and DB_PATH.exists():
        DB_PATH.unlink()
    ensure_ready()
    print(f"Database ready at {DB_PATH}")

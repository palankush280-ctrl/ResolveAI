import re
import sqlite3
import threading
from datetime import datetime

from src import db


def test_a_connection_can_be_used_from_another_thread(tmp_path):
    """FastAPI sets a request's connection up on one worker thread and uses it on another.
    This once crashed every concurrent request with an 'Internal Server Error'."""
    conn = db.connect(tmp_path / "t.db")
    db.init_db(conn)
    result = {}

    def other_thread():
        try:
            result["rows"] = conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
        except Exception as e:  # noqa: BLE001
            result["error"] = repr(e)
    t = threading.Thread(target=other_thread)
    t.start()
    t.join()
    assert result == {"rows": 0}


def test_old_databases_get_the_new_columns(tmp_path):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript("""
        CREATE TABLE tickets (id TEXT PRIMARY KEY, customer_email TEXT NOT NULL, message TEXT NOT NULL,
            reply TEXT NOT NULL, status TEXT NOT NULL, intent TEXT, escalation_reason TEXT, system_error TEXT,
            steps INTEGER, tool_calls TEXT, citations TEXT, trace TEXT, created_at TEXT NOT NULL);
        CREATE TABLE approvals (id INTEGER PRIMARY KEY, action TEXT NOT NULL, order_id TEXT, amount REAL,
            kind TEXT, reason TEXT, note TEXT, status TEXT NOT NULL DEFAULT 'pending', requested_by TEXT,
            reviewer TEXT, decision_note TEXT, created_at TEXT NOT NULL, decided_at TEXT);
        INSERT INTO tickets VALUES ('T-old','a@b.com','hi','reply','resolved',NULL,NULL,NULL,3,'[]','[]','[]','2026-01-01T00:00:00');
    """)
    old.commit()
    old.close()
    conn = db.connect(path)
    db.init_db(conn)
    db.init_db(conn)                                           # running it twice is harmless
    cols = {r["name"] for t in ("tickets", "approvals") for r in conn.execute(f"PRAGMA table_info({t})")}
    assert {"staff_reply", "handled_by", "handled_at", "ticket_id"} <= cols
    assert conn.execute("SELECT id FROM tickets").fetchone()[0] == "T-old"      # existing data survives


def test_sample_orders_are_valid_and_cover_the_policy_cases(tmp_path):
    conn = db.connect(tmp_path / "s.db")
    db.init_db(conn)
    conn.execute("INSERT INTO customers (name, email) VALUES ('Rahul', 'rahul@mail.com')")
    ids = db.create_sample_orders(conn, "rahul@mail.com", datetime(2026, 12, 20))
    assert len(ids) == 5 and all(re.fullmatch(r"[A-Z][0-9]{4}", i) for i in ids)
    rows = {r["item"]: r for r in conn.execute("SELECT o.*, c.email FROM orders o JOIN customers c ON c.id=o.customer_id")}
    assert {r["email"] for r in rows.values()} == {"rahul@mail.com"}
    assert rows["Floor lamp"]["issue"] == "damaged" and rows["Monitor stand"]["status"] == "processing"
    assert rows["E-book bundle"]["category"] == "digital"
    assert conn.execute("SELECT COUNT(*) FROM payments").fetchone()[0] == 5
    assert db.create_sample_orders(conn, "nobody@mail.com") == []                # unknown customer: nothing

"""Accounts, passwords, sessions, lockout."""
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from src import api, auth, db
from tests.test_api import DEMO_PASSWORD, STAFF_PASSWORD, client_as, env, q  # noqa: F401  (fixtures)


def test_passwords_are_hashed_salted_and_verifiable():
    a, b = auth.hash_password("correct horse"), auth.hash_password("correct horse")
    assert a != b and "correct horse" not in a                  # random salt, no plain text
    assert auth.verify_password("correct horse", a)
    assert not auth.verify_password("wrong", a)
    assert not auth.verify_password("x", "garbage") and not auth.verify_password("x", "scrypt$1$zz$zz")


def test_passwords_and_tokens_are_never_stored_in_plain_text(env):
    c = TestClient(api.app)
    c.post("/auth/signup", json={"email": "new@mail.com", "password": "my-secret-pass"})
    token = c.cookies.get(api.COOKIE)
    dump = " ".join(str(tuple(r)) for t in ("users", "sessions") for r in q(env, f"SELECT * FROM {t}"))
    assert "my-secret-pass" not in dump and token not in dump


def test_signup_logs_you_in_and_cannot_touch_other_peoples_orders(env):
    c = TestClient(api.app)
    r = c.post("/auth/signup", json={"email": "New.Person@Mail.com", "password": "my-secret-pass",
                                     "name": "New Person"})
    assert r.status_code == 200 and r.json() == {"email": "new.person@mail.com", "name": "New Person",
                                                 "role": "customer"}
    assert c.get("/auth/me").json()["email"] == "new.person@mail.com"
    assert len(c.get("/me/orders").json()) == 5                 # sample orders to ask about
    reply = c.post("/tickets", json={"message": "Please refund order A1001"}).json()["reply"]
    assert "does not belong" in reply                            # a new customer cannot touch demo orders


def test_signup_validation_and_duplicates(env):
    c = TestClient(api.app)
    assert c.post("/auth/signup", json={"email": "aisha@example.com", "password": "another-pass1"}).status_code == 409
    assert c.post("/auth/signup", json={"email": "admin@resolveai.test", "password": "another-pass1"}).status_code == 409
    assert c.post("/auth/signup", json={"email": "not-an-email", "password": "another-pass1"}).status_code == 400
    assert c.post("/auth/signup", json={"email": "ok@mail.com", "password": "short"}).status_code == 422


def test_login_errors_do_not_reveal_which_emails_exist(env):
    c = TestClient(api.app)
    wrong_pw = c.post("/auth/login", json={"email": "aisha@example.com", "password": "nope-nope-1"})
    no_user = c.post("/auth/login", json={"email": "ghost@example.com", "password": "nope-nope-1"})
    assert wrong_pw.status_code == no_user.status_code == 401
    assert wrong_pw.json() == no_user.json() == {"detail": "Incorrect email or password."}


def test_lockout_after_repeated_failures_even_with_the_right_password(env):
    c = TestClient(api.app)
    for _ in range(auth.MAX_FAILED):
        assert c.post("/auth/login", json={"email": "aisha@example.com", "password": "bad-pass-1"}).status_code == 401
    locked = c.post("/auth/login", json={"email": "aisha@example.com", "password": DEMO_PASSWORD})
    assert locked.status_code == 429


def test_logout_really_ends_the_session(env):
    c = client_as("aisha@example.com")
    token = c.cookies.get(api.COOKIE)
    assert c.get("/auth/me").status_code == 200
    assert c.post("/auth/logout").json() == {"ok": True}
    assert c.get("/auth/me").status_code == 401
    replay = TestClient(api.app)
    replay.cookies.set(api.COOKIE, token)                        # someone copied the old cookie
    assert replay.get("/auth/me").status_code == 401
    assert TestClient(api.app).post("/auth/logout").status_code == 200   # logging out twice is harmless


def test_expired_sessions_are_rejected(env):
    conn = db.connect(env["path"])
    user_id = conn.execute("SELECT id FROM users WHERE email='aisha@example.com'").fetchone()[0]
    token = auth.create_session(conn, user_id, now=datetime.now() - timedelta(hours=auth.SESSION_HOURS + 1))
    assert auth.user_for_token(conn, token) is None
    fresh = auth.create_session(conn, user_id)
    assert auth.user_for_token(conn, fresh)["email"] == "aisha@example.com"
    conn.close()


def test_session_cookie_is_httponly_and_samesite(env):
    r = TestClient(api.app).post("/auth/login", json={"email": "aisha@example.com", "password": DEMO_PASSWORD})
    header = r.headers["set-cookie"].lower()
    assert "httponly" in header and "samesite=lax" in header


def test_staff_accounts_exist_with_roles(env):
    from tests.test_api import staff
    assert staff("admin@resolveai.test").get("/staff/auth/me").json()["role"] == "admin"
    assert staff("reviewer@resolveai.test").get("/staff/auth/me").json()["role"] == "reviewer"


@pytest.mark.parametrize("mode,expected", [(None, 0), ("0", 0), ("1", 20)])
def test_demo_customer_logins_exist_only_when_asked_for(tmp_path, monkeypatch, mode, expected):
    monkeypatch.delenv("DEMO_MODE", raising=False)
    if mode is not None:
        monkeypatch.setenv("DEMO_MODE", mode)
    c = db.connect(tmp_path / "x.db")
    db.init_db(c)
    db.seed(c, datetime.now())
    auth.seed_users(c)
    assert c.execute("SELECT COUNT(*) FROM users WHERE role='customer'").fetchone()[0] == expected
    assert c.execute("SELECT COUNT(*) FROM users WHERE role!='customer'").fetchone()[0] == 2


def test_blank_passwords_in_env_fall_back_to_defaults_instead_of_crashing(tmp_path, monkeypatch):
    """.env.example ships with STAFF_PASSWORD= (empty). That must not break startup."""
    monkeypatch.setenv("STAFF_PASSWORD", "")
    monkeypatch.setenv("DEMO_PASSWORD", "")
    monkeypatch.setenv("DEMO_MODE", "1")
    c = db.connect(tmp_path / "blank.db")
    db.init_db(c)
    db.seed(c, datetime.now())
    auth.seed_users(c)
    staff = c.execute("SELECT password_hash FROM users WHERE email='admin@resolveai.test'").fetchone()
    assert auth.verify_password(auth.DEFAULT_STAFF_PASSWORD, staff[0])
    demo = c.execute("SELECT password_hash FROM users WHERE email='aisha@example.com'").fetchone()
    assert auth.verify_password("demo1234", demo[0])


def test_old_default_staff_names_are_renamed_but_custom_names_are_kept(tmp_path):
    c = db.connect(tmp_path / "names.db")
    db.init_db(c)
    auth.seed_users(c)
    c.execute("UPDATE users SET name='Admin' WHERE email='admin@resolveai.test'")        # an older database
    c.execute("UPDATE users SET name='Maya Rao' WHERE email='reviewer@resolveai.test'")  # a name someone chose
    c.commit()
    auth.seed_users(c)
    names = dict(c.execute("SELECT email, name FROM users WHERE role != 'customer'").fetchall())
    assert names == {"admin@resolveai.test": "Support Admin", "reviewer@resolveai.test": "Maya Rao"}

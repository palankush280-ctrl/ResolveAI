import os

import pytest

os.environ.setdefault("SCRYPT_N", "16")        # cheap password hashing so tests stay fast


@pytest.fixture(autouse=True)
def _clean_login_lockouts():
    from src import auth
    auth.reset_lockouts()
    yield
    auth.reset_lockouts()

"""backend/security.py (JWT, lockout) and password hashing in backend/mongo_db.py."""
import hashlib
import time

import pytest
from fastapi import HTTPException

from backend import mongo_db, security

pytestmark = pytest.mark.unit


def test_jwt_round_trip():
    token = security.create_jwt_token({"username": "asha", "role": "patient"})
    payload = security.decode_jwt_token(token)
    assert payload["username"] == "asha" and payload["role"] == "patient" and "exp" in payload


def test_tampered_jwt_is_rejected():
    token = security.create_jwt_token({"username": "asha", "role": "patient"})
    head, body, sig = token.split(".")
    assert security.decode_jwt_token(f"{head}.{body}.{sig[:-2]}xx") is None
    assert security.decode_jwt_token("not-a-token") is None


def test_bearer_header_parsing():
    token = security.create_jwt_token({"username": "asha"})
    assert security.get_current_user_from_header(f"Bearer {token}")["username"] == "asha"
    assert security.get_current_user_from_header(None) is None
    assert security.get_current_user_from_header(token) is None  # missing "Bearer"


def test_lockout_after_five_failures_and_reset():
    who = f"lockout-unit-{time.time()}"
    for attempt in range(1, security.MAX_FAILED_ATTEMPTS):
        assert security.record_failed_login(who) == attempt
        security.check_account_lockout(who)  # not locked yet
    security.record_failed_login(who)
    with pytest.raises(HTTPException) as exc:
        security.check_account_lockout(who)
    assert exc.value.status_code == 429
    security.reset_failed_login(who)
    security.check_account_lockout(who)  # unlocked again


def test_passwords_are_bcrypt_hashed():
    h = mongo_db.hash_password("S3cret!")
    assert h.startswith("$2") and h != "S3cret!"
    assert mongo_db.verify_password("S3cret!", h)
    assert not mongo_db.verify_password("wrong", h)


def test_legacy_sha256_hash_still_verifies():
    # used when bcrypt was unavailable: sha256(fixed salt + password); upgraded to bcrypt on login
    legacy = hashlib.sha256(("tns_therapy_salt_2026" + "pw").encode()).hexdigest()
    assert mongo_db.verify_password("pw", legacy)
    assert not mongo_db.verify_password("other", legacy)

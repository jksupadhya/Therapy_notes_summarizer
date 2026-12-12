"""Login, registration, lockout and portal separation (backend/apis.py)."""
import pytest

from tests.conftest import make_username

pytestmark = pytest.mark.integration


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "healthy"


def test_register_returns_patient_token(patient):
    assert patient["token"].count(".") == 2  # a JWT


def test_login_success(client, patient):
    r = client.post("/api/login", json={"username": patient["username"], "password": patient["password"], "portal": "patient"})
    assert r.status_code == 200
    body = r.json()
    assert body["role"] == "patient" and body["username"] == patient["username"] and body["token"]


def test_login_wrong_password(client, patient):
    r = client.post("/api/login", json={"username": patient["username"], "password": "wrong-password"})
    assert r.status_code == 401 and "Invalid username or password" in r.json()["detail"]


def test_patient_cannot_use_staff_portal(client, patient):
    r = client.post("/api/login", json={"username": patient["username"], "password": patient["password"], "portal": "therapist"})
    assert r.status_code == 403


def test_lockout_after_five_failed_logins(client, db):
    who = make_username("lockout")
    codes = [client.post("/api/login", json={"username": who, "password": "x"}).status_code for _ in range(6)]
    assert codes[:5] == [401] * 5 and codes[5] == 429


def test_me_with_issued_token(client, patient):
    r = client.get("/api/me", params={"token": patient["token"]})
    assert r.status_code == 200 and r.json()["username"] == patient["username"]


def test_me_without_token_is_guest(client):
    assert client.get("/api/me").json()["role"] == "guest"


@pytest.mark.parametrize("payload,status", [
    ({"username": "", "password": "x", "name": "N"}, 400),                                  # missing username
    ({"username": "u", "password": "", "name": "N"}, 400),                                  # missing password
    ({"username": "u", "password": "p", "name": ""}, 400),                                  # missing name
    ({"username": "u", "password": "p", "name": "N", "role": "therapist"}, 403),            # staff can't self-register
    ({"username": "u", "password": "p", "name": "N", "role": "patient"}, 400),              # no age/gender/phone
    ({"username": "u", "password": "p", "name": "N", "role": "patient",
      "profile": {"age": 200, "gender": "Male", "phone": "+15550100"}}, 400),               # invalid age
])
def test_register_validation(client, db, payload, status):
    payload = {**payload, "username": make_username("reg_" + (payload["username"] or "blank")) if payload["username"] else ""}
    assert client.post("/api/register", json=payload).status_code == status


def test_duplicate_username_rejected(client, patient):
    r = client.post("/api/register", json={"username": patient["username"], "password": "p", "name": "Dup", "role": "patient",
                                           "profile": {"age": 30, "gender": "Male", "phone": "+15550100"}})
    assert r.status_code == 400 and "already taken" in r.json()["detail"]


def test_password_stored_as_bcrypt(db, patient):
    user = db.get_db().users.find_one({"username": patient["username"]})
    assert user["password_hash"].startswith("$2") and patient["password"] not in user["password_hash"]


def test_profile_stored_on_user(db, patient):
    prof = db.get_db().users.find_one({"username": patient["username"]})["profile"]
    assert prof["age"] == 41 and prof["occupation"] == "Librarian"


def test_update_profile(client, patient):
    r = client.put(f"/api/patients/{patient['username']}/profile", json={"blood_group": "O+"})
    assert r.status_code == 200 and r.json()["profile"]["blood_group"] == "O+"
    assert client.put(f"/api/patients/{patient['username']}/profile", json={"blood_group": "Q"}).status_code == 400
    assert client.put("/api/patients/pytest_nobody/profile", json={"blood_group": "O+"}).status_code == 404


def test_forgot_password_unknown_user(client, db):
    assert client.post("/api/auth/forgot-password", json={"identifier": make_username("nobody")}).status_code == 404


def test_forgot_password_does_not_leak_code(client, patient):
    r = client.post("/api/auth/forgot-password", json={"identifier": patient["username"]})
    assert r.status_code == 200 and "code" not in r.json()


def test_patient_list_requires_login(client):
    assert client.get("/api/admin/patients").status_code == 401


def test_staff_endpoints_check_the_role(client, patient):
    from backend import security
    as_patient = {"Authorization": f"Bearer {patient['token']}"}
    assert client.get("/api/admin/patients", headers=as_patient).status_code == 403
    assert client.get("/api/security/audit-logs").status_code == 401
    staff = {"Authorization": "Bearer " + security.create_jwt_token({"username": "pytest_staff", "role": "therapist"})}
    assert client.get("/api/admin/patients", headers=staff).status_code == 200
    assert client.get("/api/admin/patients", headers={"Authorization": "Bearer not-a-token"}).status_code == 401

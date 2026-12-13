"""E-mail OTP: code lifecycle (unit) and the two-step login (needs the app, uses the env admin)."""
import pytest

from backend import otp


@pytest.fixture(autouse=True)
def dev_otp(monkeypatch):
    monkeypatch.setenv("OTP_ENABLED", "true")
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.setenv("OTP_CODE_IN_RESPONSE", "true")  # lets the test read the code instead of an inbox


@pytest.mark.unit
def test_code_accepted_once():
    ch = otp.start("login", "a@example.com", "alice")
    assert len(ch["code"]) == 6 and ch["masked_email"].endswith("@example.com")
    assert otp.verify(ch["challenge_id"], ch["code"], "login")["subject"] == "alice"
    with pytest.raises(otp.OtpError) as e:
        otp.verify(ch["challenge_id"], ch["code"], "login")
    assert e.value.status == 410


@pytest.mark.unit
def test_wrong_code_then_lockout():
    ch = otp.start("login", "a@example.com", "alice")
    wrong = "000000" if ch["code"] != "000000" else "111111"
    statuses = []
    for _ in range(6):
        try:
            otp.verify(ch["challenge_id"], wrong, "login")
        except otp.OtpError as e:
            statuses.append(e.status)
    assert statuses[:4] == [400] * 4 and statuses[-1] == 410
    with pytest.raises(otp.OtpError):  # even the right code is dead now
        otp.verify(ch["challenge_id"], ch["code"], "login")


@pytest.mark.unit
def test_purpose_must_match_and_email_validated():
    ch = otp.start("register", "b@example.com", "bob")
    with pytest.raises(otp.OtpError):
        otp.verify(ch["challenge_id"], ch["code"], "login")
    with pytest.raises(otp.OtpError):
        otp.start("login", "not-an-email", "x")


@pytest.mark.unit
def test_resend_cooldown():
    ch = otp.start("login", "c@example.com", "carol")
    with pytest.raises(otp.OtpError) as e:
        otp.resend(ch["challenge_id"])
    assert e.value.status == 429


@pytest.mark.unit
def test_mode_auto_needs_smtp(monkeypatch):
    monkeypatch.setenv("OTP_ENABLED", "auto")
    assert not otp.otp_enabled()
    for k, v in (("SMTP_HOST", "smtp.example.com"), ("SMTP_USER", "u"), ("SMTP_PASSWORD", "p")):
        monkeypatch.setenv(k, v)
    assert otp.otp_enabled()
    monkeypatch.setenv("OTP_ENABLED", "false")
    assert not otp.otp_enabled()


@pytest.mark.unit
def test_two_step_login(client, monkeypatch):
    monkeypatch.setenv("APP_USERNAME", "otp_env_admin")
    monkeypatch.setenv("APP_PASSWORD", "env-pass-123")
    monkeypatch.setenv("APP_EMAIL", "owner@example.com")
    first = client.post("/api/login", json={"username": "otp_env_admin", "password": "env-pass-123", "portal": "admin"}).json()
    assert first["otp_required"] and "token" not in first
    bad = client.post("/api/login/verify-otp", json={"challenge_id": first["challenge_id"], "code": "abc"})
    assert bad.status_code == 400
    ok = client.post("/api/login/verify-otp", json={"challenge_id": first["challenge_id"], "code": first["code"]})
    assert ok.status_code == 200 and ok.json()["token"]

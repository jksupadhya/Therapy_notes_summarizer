"""Mail relay request shape (no network: urlopen is replaced)."""
import io
import json

import pytest

from backend import mailer


class FakeResp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


@pytest.mark.unit
def test_relay_sends_secret_and_fields(monkeypatch):
    seen = {}

    def fake_urlopen(req, timeout=0):
        seen["url"], seen["body"] = req.full_url, json.loads(req.data)
        return FakeResp(b'{"ok": true}')

    monkeypatch.setenv("MAIL_RELAY_URL", "https://script.google.com/macros/s/X/exec")
    monkeypatch.setenv("MAIL_RELAY_SECRET", "s3")
    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    assert mailer.smtp_configured()
    mailer.send_mail("a@example.com", "Hi", "Body")
    assert seen["body"] == {"secret": "s3", "to": "a@example.com", "subject": "Hi", "body": "Body"}


@pytest.mark.unit
def test_relay_refusal_raises(monkeypatch):
    monkeypatch.setenv("MAIL_RELAY_URL", "https://x")
    monkeypatch.setenv("MAIL_RELAY_SECRET", "bad")
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: FakeResp(b'{"ok": false, "error": "forbidden"}'))
    with pytest.raises(RuntimeError):
        mailer.send_mail("a@example.com", "Hi", "Body")

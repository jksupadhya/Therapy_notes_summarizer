"""Plain-text e-mail over SMTP (used for one-time codes and reminders).

Set SMTP_HOST, SMTP_USER and SMTP_PASSWORD (and optionally SMTP_PORT=587, SMTP_FROM). Port 465 uses
SSL, anything else uses STARTTLS. With a Gmail account, use an App Password, not the account password.
"""
import os
import smtplib
from email.message import EmailMessage


def relay_configured() -> bool:
    """Google Apps Script web app that sends through a Gmail account (docs/gmail_relay.gs)."""
    return bool(os.getenv("MAIL_RELAY_URL", "").strip() and os.getenv("MAIL_RELAY_SECRET", "").strip())


def _send_via_relay(to: str, subject: str, body: str) -> None:
    import json
    import urllib.request
    req = urllib.request.Request(
        os.getenv("MAIL_RELAY_URL", "").strip(), method="POST",
        data=json.dumps({"secret": os.getenv("MAIL_RELAY_SECRET", "").strip(), "to": to,
                         "subject": subject, "body": body}).encode(),
        headers={"content-type": "application/json"})
    # Apps Script answers the POST with a redirect to the result; urllib follows it.
    with urllib.request.urlopen(req, timeout=25) as resp:
        result = json.loads(resp.read().decode() or "{}")
    if not result.get("ok"):
        raise RuntimeError(f"relay: {result.get('error', 'failed')}")


def api_configured() -> bool:
    """Brevo's HTTPS e-mail API (works where the host blocks SMTP ports, e.g. Render)."""
    return bool(os.getenv("BREVO_API_KEY", "").strip() and os.getenv("SMTP_FROM", "").strip())


def smtp_configured() -> bool:
    """True when some way of sending mail is set up (the name is kept for existing callers)."""
    return relay_configured() or api_configured() or bool(os.getenv("SMTP_HOST", "").strip() and os.getenv("SMTP_USER", "").strip()
                                    and os.getenv("SMTP_PASSWORD", "").strip())


def _send_via_brevo(to: str, subject: str, body: str) -> None:
    import json
    import urllib.request
    sender = os.getenv("SMTP_FROM", "").strip()
    name, _, addr = sender.rpartition("<")
    addr = addr.rstrip(">").strip() if addr else sender
    payload = {"sender": {"email": addr, **({"name": name.strip()} if name.strip() else {})},
               "to": [{"email": to}], "subject": subject, "textContent": body}
    req = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/email", data=json.dumps(payload).encode(), method="POST",
        headers={"api-key": os.getenv("BREVO_API_KEY", "").strip(), "content-type": "application/json",
                 "accept": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        if resp.status >= 300:
            raise RuntimeError(f"Brevo HTTP {resp.status}")


def send_mail(to: str, subject: str, body: str) -> None:
    if relay_configured():
        return _send_via_relay(to, subject, body)
    if api_configured():
        return _send_via_brevo(to, subject, body)
    host = os.getenv("SMTP_HOST", "").strip()
    port = int(os.getenv("SMTP_PORT", "587") or 587)
    user = os.getenv("SMTP_USER", "").strip()
    password = os.getenv("SMTP_PASSWORD", "")
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = os.getenv("SMTP_FROM", "").strip() or user
    msg["To"] = to
    msg.set_content(body)
    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=15) as server:
            server.login(user, password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=15) as server:
            server.starttls()
            server.login(user, password)
            server.send_message(msg)

"""Plain-text e-mail over SMTP (used for one-time codes and reminders).

Set SMTP_HOST, SMTP_USER and SMTP_PASSWORD (and optionally SMTP_PORT=587, SMTP_FROM). Port 465 uses
SSL, anything else uses STARTTLS. With a Gmail account, use an App Password, not the account password.
"""
import os
import smtplib
from email.message import EmailMessage


def api_configured() -> bool:
    """Brevo's HTTPS e-mail API (works where the host blocks SMTP ports, e.g. Render)."""
    return bool(os.getenv("BREVO_API_KEY", "").strip() and os.getenv("SMTP_FROM", "").strip())


def smtp_configured() -> bool:
    """True when some way of sending mail is set up (the name is kept for existing callers)."""
    return api_configured() or bool(os.getenv("SMTP_HOST", "").strip() and os.getenv("SMTP_USER", "").strip()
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

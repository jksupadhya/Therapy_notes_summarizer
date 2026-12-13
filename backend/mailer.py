"""Plain-text e-mail over SMTP (used for one-time codes and reminders).

Set SMTP_HOST, SMTP_USER and SMTP_PASSWORD (and optionally SMTP_PORT=587, SMTP_FROM). Port 465 uses
SSL, anything else uses STARTTLS. With a Gmail account, use an App Password, not the account password.
"""
import os
import smtplib
from email.message import EmailMessage


def smtp_configured() -> bool:
    return bool(os.getenv("SMTP_HOST", "").strip() and os.getenv("SMTP_USER", "").strip()
                and os.getenv("SMTP_PASSWORD", "").strip())


def send_mail(to: str, subject: str, body: str) -> None:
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

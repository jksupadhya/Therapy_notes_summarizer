"""One-time passcodes (OTP) sent by e-mail for sign-in and patient registration.

How it stays safe:
  * 6-digit codes from ``secrets`` (not ``random``); only a salted HMAC of the code is kept in memory.
  * A challenge expires (login 5 min, register 10 min), allows 5 wrong guesses, and works once.
  * Resend is limited (30 s apart, 5 per challenge) and new registrations are limited per e-mail.
  * The code is e-mailed over SMTP. It is never written to the log or the response unless you set
    ``OTP_ENABLED=true`` without SMTP (dev) or ``OTP_CODE_IN_RESPONSE=true`` (demo).

Mode (``OTP_ENABLED``): ``auto`` (default) = on only when SMTP is configured, so an app without a mail
server is not locked out; ``true`` = always on; ``false`` = off.

Challenges live in this process's memory (Render runs one instance). A restart just means asking for a
new code.
"""
import hashlib
import hmac
import logging
import os
import re
import secrets
import threading
import time
from typing import Any, Dict, Optional

from backend.mailer import send_mail, smtp_configured

log = logging.getLogger(__name__)

CODE_LENGTH = 6
LOGIN_TTL = 300
REGISTER_TTL = 600
MAX_ATTEMPTS = 5
RESEND_COOLDOWN = 30
MAX_SENDS = 5
REGISTER_LIMIT = (5, 3600)  # new registration challenges per e-mail per hour

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_lock = threading.Lock()
_challenges: Dict[str, Dict[str, Any]] = {}
_register_log: Dict[str, list] = {}
last_send = {"ok": None, "error": None, "at": None}  # outcome of the latest e-mail (no addresses or secrets)
_KEY = secrets.token_bytes(32)  # per-process key for hashing codes


class OtpError(Exception):
    """A user-facing problem; ``status`` is the HTTP status to return."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message, self.status = message, status


# ----------------------------------------------------------------- configuration
def otp_enabled() -> bool:
    mode = os.getenv("OTP_ENABLED", "auto").strip().lower()
    if mode in ("false", "0", "no", "off"):
        return False
    if mode in ("true", "1", "yes", "on"):
        return True
    return smtp_configured()


def is_valid_email(value: str) -> bool:
    return bool(_EMAIL_RE.match((value or "").strip())) and len(value) <= 254


def mask_email(email: str) -> str:
    local, _, domain = (email or "").partition("@")
    if not domain:
        return "your email"
    return f"{local[:1]}{'*' * max(2, len(local) - 1)}@{domain}"


# ----------------------------------------------------------------- sending
def _send_email(to: str, code: str, purpose: str, ttl: int) -> None:
    what = "complete your registration" if purpose == "register" else "sign in"
    send_mail(
        to,
        f"Your Therapy Notes verification code: {code}",
        f"Your verification code to {what} is {code}.\n\n"
        f"It expires in {ttl // 60} minutes and can be used once. "
        "If you did not request it, ignore this email and do not share the code with anyone.",
    )


def _deliver(email: str, code: str, purpose: str, ttl: int) -> None:
    if smtp_configured():
        try:
            _send_email(email, code, purpose, ttl)
            last_send.update(ok=True, error=None, at=time.time())
        except Exception as exc:
            code = getattr(exc, "smtp_code", None) or getattr(exc, "code", None) or getattr(exc, "errno", None)
            reason = type(exc).__name__ + (f" {code}" if code else "")
            last_send.update(ok=False, error=reason, at=time.time())
            log.error("OTP e-mail failed (%s)", reason)
            raise OtpError("We couldn't send the verification email. Please try again in a moment.", 502)
    else:  # dev only (OTP_ENABLED=true without SMTP)
        log.warning("SMTP not configured; OTP for %s is %s", mask_email(email), code)


# ----------------------------------------------------------------- challenges
def _digest(salt: bytes, code: str) -> bytes:
    return hmac.new(_KEY, salt + code.encode(), hashlib.sha256).digest()


def _purge(now: float) -> None:
    for cid in [c for c, v in _challenges.items() if v["expires"] < now]:
        _challenges.pop(cid, None)


def _issue(ch: Dict[str, Any]) -> Optional[str]:
    """Create a fresh code for challenge ``ch`` (caller holds the lock). Returns it for e-mailing."""
    code = f"{secrets.randbelow(10 ** CODE_LENGTH):0{CODE_LENGTH}d}"
    ch["salt"] = secrets.token_bytes(16)
    ch["hash"] = _digest(ch["salt"], code)
    ch["attempts"] = 0
    ch["expires"] = time.time() + ch["ttl"]
    ch["last_sent"] = time.time()
    ch["sends"] += 1
    return code


def start(purpose: str, email: str, subject: str, data: Optional[dict] = None) -> Dict[str, Any]:
    """Begin a challenge and e-mail the code. ``purpose`` is "login" or "register"."""
    if not is_valid_email(email):
        raise OtpError("A valid email address is required to receive the verification code.")
    now = time.time()
    ttl = REGISTER_TTL if purpose == "register" else LOGIN_TTL
    with _lock:
        _purge(now)
        if purpose == "register":
            limit, window = REGISTER_LIMIT
            recent = [t for t in _register_log.get(email.lower(), []) if now - t < window]
            if len(recent) >= limit:
                raise OtpError("Too many verification requests for this email. Please try again later.", 429)
            _register_log[email.lower()] = recent + [now]
        cid = secrets.token_urlsafe(24)
        ch = {"purpose": purpose, "email": email.strip(), "subject": subject, "data": data or {},
              "ttl": ttl, "sends": 0, "used": False}
        code = _issue(ch)
        _challenges[cid] = ch
    try:
        _deliver(ch["email"], code, purpose, ttl)
    except OtpError:
        with _lock:
            _challenges.pop(cid, None)
        raise
    out = {"challenge_id": cid, "masked_email": mask_email(ch["email"]), "expires_in": ttl,
           "resend_in": RESEND_COOLDOWN}
    if os.getenv("OTP_CODE_IN_RESPONSE", "false").lower() == "true":  # demo only
        out["code"] = code
    return out


def resend(challenge_id: str) -> Dict[str, Any]:
    now = time.time()
    with _lock:
        ch = _challenges.get(challenge_id)
        if not ch or ch["expires"] < now - 60 or ch["used"]:
            raise OtpError("This verification has expired. Please start again.", 410)
        if ch["sends"] >= MAX_SENDS:
            raise OtpError("Too many codes requested. Please start again.", 429)
        wait = RESEND_COOLDOWN - (now - ch["last_sent"])
        if wait > 0:
            raise OtpError(f"Please wait {int(wait) + 1} seconds before requesting another code.", 429)
        code = _issue(ch)
        email, purpose, ttl = ch["email"], ch["purpose"], ch["ttl"]
    _deliver(email, code, purpose, ttl)
    out = {"challenge_id": challenge_id, "masked_email": mask_email(email), "expires_in": ttl,
           "resend_in": RESEND_COOLDOWN}
    if os.getenv("OTP_CODE_IN_RESPONSE", "false").lower() == "true":
        out["code"] = code
    return out


def verify(challenge_id: str, code: str, purpose: str) -> Dict[str, Any]:
    """Check a code. Returns the challenge (``subject``, ``data``) and consumes it on success."""
    now = time.time()
    code = re.sub(r"\s+", "", code or "")
    with _lock:
        _purge(now)
        ch = _challenges.get(challenge_id)
        if not ch or ch["purpose"] != purpose or ch["used"]:
            raise OtpError("This verification has expired. Please start again.", 410)
        if ch["attempts"] >= MAX_ATTEMPTS:
            _challenges.pop(challenge_id, None)
            raise OtpError("Too many incorrect codes. Please start again.", 429)
        ch["attempts"] += 1
        ok = len(code) == CODE_LENGTH and code.isdigit() and hmac.compare_digest(_digest(ch["salt"], code), ch["hash"])
        if not ok:
            left = MAX_ATTEMPTS - ch["attempts"]
            if left <= 0:
                _challenges.pop(challenge_id, None)
                raise OtpError("Too many incorrect codes. Please start again.", 429)
            raise OtpError(f"Incorrect code. {left} attempt{'s' if left != 1 else ''} left.", 400)
        ch["used"] = True
        _challenges.pop(challenge_id, None)
        return {"subject": ch["subject"], "data": ch["data"], "email": ch["email"]}

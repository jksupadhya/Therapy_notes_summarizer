import os
import time
import hmac
import hashlib
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
import json
import base64
from fastapi import HTTPException, Header, Depends, status

try:
    import jwt
except ImportError:
    jwt = None

# Secret key for JWT signing (override via JWT_SECRET in .env)
JWT_SECRET = os.getenv("JWT_SECRET", "tns_clinical_secure_jwt_secret_key_2026_hipaa")
JWT_ALGORITHM = "HS256"
JWT_EXPIRATION_HOURS = 24

# In-memory brute-force protection tracking
# { username_or_ip: { "attempts": int, "locked_until": float } }
_failed_logins: Dict[str, Dict[str, Any]] = {}
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_DURATION_SECONDS = 300  # 5 minutes

def check_account_lockout(identifier: str) -> None:
    """Raises HTTPException(429) if the account or IP is temporarily locked out."""
    now = time.time()
    record = _failed_logins.get(identifier.lower())
    if record:
        locked_until = record.get("locked_until", 0)
        if now < locked_until:
            remaining = int(locked_until - now)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Security alert: Too many failed login attempts. Access temporarily locked for {remaining} seconds."
            )
        elif locked_until > 0 and now >= locked_until:
            # Lockout expired; reset attempts
            del _failed_logins[identifier.lower()]

def record_failed_login(identifier: str) -> int:
    """Increments failed attempt count and applies lockout if threshold is exceeded."""
    now = time.time()
    key = identifier.lower()
    if key not in _failed_logins:
        _failed_logins[key] = {"attempts": 1, "locked_until": 0}
    else:
        _failed_logins[key]["attempts"] += 1

    attempts = _failed_logins[key]["attempts"]
    if attempts >= MAX_FAILED_ATTEMPTS:
        _failed_logins[key]["locked_until"] = now + LOCKOUT_DURATION_SECONDS

    return attempts

def reset_failed_login(identifier: str) -> None:
    """Clears failed login count after successful authentication."""
    key = identifier.lower()
    if key in _failed_logins:
        del _failed_logins[key]

def create_jwt_token(payload: Dict[str, Any]) -> str:
    """Create a signed JWT token with 24-hour expiration."""
    now = datetime.utcnow()
    token_data = payload.copy()
    exp = now + timedelta(hours=JWT_EXPIRATION_HOURS)
    token_data.update({
        "iat": now.timestamp() if jwt is None else now,
        "exp": exp.timestamp() if jwt is None else exp,
    })
    if jwt is not None:
        return jwt.encode(token_data, JWT_SECRET, algorithm=JWT_ALGORITHM)
    # Fallback to HMAC-signed token
    header = base64.urlsafe_b64encode(b'{"alg":"HS256","typ":"JWT"}').decode().rstrip("=")
    payload_str = base64.urlsafe_b64encode(json.dumps(token_data).encode()).decode().rstrip("=")
    msg = f"{header}.{payload_str}".encode()
    sig = base64.urlsafe_b64encode(hmac.new(JWT_SECRET.encode(), msg, hashlib.sha256).digest()).decode().rstrip("=")
    return f"{header}.{payload_str}.{sig}"

def decode_jwt_token(token: str) -> Optional[Dict[str, Any]]:
    """Decode and cryptographically verify a JWT token."""
    if jwt is not None:
        try:
            payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
            return payload
        except (jwt.ExpiredSignatureError, jwt.InvalidTokenError):
            return None
    # Fallback HMAC decoder
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        header, payload_b64, sig = parts
        msg = f"{header}.{payload_b64}".encode()
        expected_sig = base64.urlsafe_b64encode(hmac.new(JWT_SECRET.encode(), msg, hashlib.sha256).digest()).decode().rstrip("=")
        if not hmac.compare_digest(sig, expected_sig):
            return None
        padding = "=" * (4 - (len(payload_b64) % 4)) if len(payload_b64) % 4 != 0 else ""
        payload = json.loads(base64.urlsafe_b64decode(payload_b64 + padding).decode())
        if payload.get("exp") and time.time() > float(payload["exp"]):
            return None
        return payload
    except Exception:
        return None

def get_current_user_from_header(authorization: Optional[str] = Header(None)) -> Optional[Dict[str, Any]]:
    """Extract user payload from Authorization Bearer token header."""
    if not authorization:
        return None
    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return decode_jwt_token(parts[1])

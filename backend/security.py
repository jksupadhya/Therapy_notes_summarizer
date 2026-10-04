import os
import time
import hmac
import hashlib
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from fastapi import HTTPException, Header, Depends, status
import jwt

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
    token_data.update({
        "iat": now,
        "exp": now + timedelta(hours=JWT_EXPIRATION_HOURS),
    })
    return jwt.encode(token_data, JWT_SECRET, algorithm=JWT_ALGORITHM)

def decode_jwt_token(token: str) -> Optional[Dict[str, Any]]:
    """Decode and cryptographically verify a JWT token."""
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return payload
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError):
        return None

def get_current_user_from_header(authorization: Optional[str] = Header(None)) -> Optional[Dict[str, Any]]:
    """Extract user payload from Authorization Bearer token header."""
    if not authorization:
        return None
    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return decode_jwt_token(parts[1])

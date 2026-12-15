"""Demo sign-in: signed, short-lived bearer tokens.

In production the token comes from the company SSO (OpenID Connect with PKCE, PRD
chapter 12). Here a demo login hands out the same kind of token for a seeded
account, so the roles and permissions behind it are the real ones.
"""

import base64
import hashlib
import hmac
import os
import time

SECRET = os.getenv("MAIHELP_AUTH_SECRET", "demo-secret-do-not-use-in-production").encode()
TOKEN_TTL_SECONDS = int(os.getenv("MAIHELP_TOKEN_TTL", str(8 * 3600)))  # one shift


def _sign(payload: str) -> str:
    return hmac.new(SECRET, payload.encode(), hashlib.sha256).hexdigest()


def issue_token(user_id: str, now: float | None = None) -> str:
    expires = int((now if now is not None else time.time()) + TOKEN_TTL_SECONDS)
    payload = f"{user_id}|{expires}"
    return base64.urlsafe_b64encode(f"{payload}|{_sign(payload)}".encode()).decode()


def verify_token(token: str, now: float | None = None) -> str | None:
    """Return the user id of a valid, unexpired token, otherwise None."""
    try:
        user_id, expires, signature = base64.urlsafe_b64decode(token.encode()).decode().rsplit("|", 2)
        valid = hmac.compare_digest(signature, _sign(f"{user_id}|{expires}"))
        fresh = int(expires) > (now if now is not None else time.time())
    except (ValueError, UnicodeError):
        return None
    return user_id if valid and fresh else None

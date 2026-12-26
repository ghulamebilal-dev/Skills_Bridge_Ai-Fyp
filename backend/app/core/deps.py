from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.models import AccountStatus, Role, User
from app.db.session import get_db

_bearer = HTTPBearer(auto_error=False)


def extract_token(request: Request,
                  creds: HTTPAuthorizationCredentials | None) -> str | None:
    """Bearer header wins; cookie is only a fallback when NO Authorization
    header was sent. A malformed/junk Authorization header must never fall
    back to the cookie (that would let callers mint fresh rate-limit
    buckets while staying authenticated via cookie)."""
    if creds:
        return creds.credentials
    if request.headers.get("authorization"):
        return None
    return request.cookies.get("access_token")


def get_current_user(request: Request, creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
                     db: Session = Depends(get_db)) -> User:
    token = extract_token(request, creds)
    if not token:
        raise HTTPException(401, "Authentication required")
    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(401, "Invalid or expired token")
    user = db.get(User, payload["sub"])
    if user is None:
        raise HTTPException(401, "Account no longer exists")
    if user.status != AccountStatus.ACTIVE:
        raise HTTPException(403, f"Account is {user.status.value.lower()}")
    if not user.email_verified:
        raise HTTPException(403, "Please verify your email before using this account")
    return user


def optional_user(request: Request, creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
                  db: Session = Depends(get_db)) -> User | None:
    try:
        return get_current_user(request, creds, db)
    except HTTPException:
        return None


def require_roles(*roles: Role):
    def _check(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, "Insufficient permissions for this operation")
        return user
    return _check

"""FastAPI dependencies: who is calling, and are they an admin?"""
from uuid import UUID

from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer

from app import users
from app.security import InvalidToken, decode_access_token
from app.users import User

# Makes the "Authorize" button appear in /docs and reads the "Authorization: Bearer ..." header.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")


def get_current_user(token: str = Depends(oauth2_scheme)) -> User:
    unauthorized = HTTPException(
        status_code=401, detail="Invalid or expired token", headers={"WWW-Authenticate": "Bearer"}
    )
    try:
        user_id = UUID(decode_access_token(token))
    except (InvalidToken, ValueError):
        raise unauthorized

    # Role and department are read from the database on every request, never from the token,
    # so an admin's change (or a deleted account) takes effect immediately.
    user = users.get_user(user_id)
    if user is None:
        raise unauthorized
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Admin access required")
    return user

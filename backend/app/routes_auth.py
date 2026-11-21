"""Registration, login, and admin user management."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, Field

from app import users
from app.deps import get_current_user, require_admin
from app.security import create_access_token, dummy_verify, verify_password
from app.users import EmailTaken, User
from app.validation import ValidationFailed, normalize_department, normalize_email

router = APIRouter(prefix="/auth", tags=["auth"])
admin_router = APIRouter(prefix="/admin", tags=["admin"])


def user_out(user: User) -> dict:
    return {"id": str(user.id), "email": user.email, "role": user.role, "department": user.department}


class RegisterRequest(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=128)


@router.post("/register", status_code=201)
def register(req: RegisterRequest):
    """Self-registration always creates an 'employee' in the 'general' department.
    Only an admin can change a user's role or department."""
    try:
        email = normalize_email(req.email)
    except ValidationFailed as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    try:
        user = users.create_user(email, req.password)
    except EmailTaken:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    return user_out(user)


@router.post("/login")
def login(form: OAuth2PasswordRequestForm = Depends()):
    """The form field called 'username' is the email address."""
    bad_login = HTTPException(
        status_code=401, detail="Incorrect email or password", headers={"WWW-Authenticate": "Bearer"}
    )
    try:
        email = normalize_email(form.username)
    except ValidationFailed:
        dummy_verify(form.password)
        raise bad_login

    found = users.get_user_with_hash(email)
    if found is None:
        dummy_verify(form.password)
        raise bad_login
    user, password_hash = found
    if not verify_password(form.password, password_hash):
        raise bad_login
    return {"access_token": create_access_token(user.id), "token_type": "bearer"}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return user_out(user)


@admin_router.get("/users")
def list_users(admin: User = Depends(require_admin)):
    return [user_out(u) for u in users.list_users()]


class UpdateUserRequest(BaseModel):
    role: Literal["employee", "admin"] | None = None
    department: str | None = None


@admin_router.patch("/users/{user_id}")
def update_user(user_id: UUID, req: UpdateUserRequest, admin: User = Depends(require_admin)):
    if req.role is None and req.department is None:
        raise HTTPException(status_code=422, detail="Provide a role or a department to change.")
    if user_id == admin.id and req.role == "employee":
        raise HTTPException(status_code=400, detail="You cannot remove your own admin role.")

    department = None
    if req.department is not None:
        try:
            department = normalize_department(req.department)
        except ValidationFailed as exc:
            raise HTTPException(status_code=422, detail=str(exc))

    updated = users.update_user(user_id, role=req.role, department=department)
    if updated is None:
        raise HTTPException(status_code=404, detail="User not found")
    return user_out(updated)

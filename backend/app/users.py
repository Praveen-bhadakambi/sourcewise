"""Database access for user accounts."""
from dataclasses import dataclass
from uuid import UUID

import psycopg

from app.db import get_conn
from app.security import hash_password
from app.validation import normalize_department


class EmailTaken(Exception):
    """An account with this email already exists."""


@dataclass(frozen=True)
class User:
    id: UUID
    email: str
    role: str
    department: str

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


_COLUMNS = "id, email, role, department"


def _to_user(row) -> User:
    return User(id=row[0], email=row[1], role=row[2], department=row[3])


def create_user(email: str, password: str, role: str = "employee", department: str = "general") -> User:
    department = normalize_department(department)
    password_hash = hash_password(password)
    with get_conn() as conn:
        try:
            row = conn.execute(
                f"""INSERT INTO users (email, password_hash, role, department)
                    VALUES (%s, %s, %s, %s) RETURNING {_COLUMNS}""",
                (email, password_hash, role, department),
            ).fetchone()
        except psycopg.errors.UniqueViolation:
            conn.rollback()
            raise EmailTaken(email)
    return _to_user(row)


def get_user_with_hash(email: str) -> tuple[User, str] | None:
    with get_conn() as conn:
        row = conn.execute(
            f"SELECT {_COLUMNS}, password_hash FROM users WHERE email = %s", (email,)
        ).fetchone()
    return (_to_user(row), row[4]) if row else None


def get_user(user_id: UUID) -> User | None:
    with get_conn() as conn:
        row = conn.execute(f"SELECT {_COLUMNS} FROM users WHERE id = %s", (user_id,)).fetchone()
    return _to_user(row) if row else None


def list_users() -> list[User]:
    with get_conn() as conn:
        rows = conn.execute(f"SELECT {_COLUMNS} FROM users ORDER BY created_at").fetchall()
    return [_to_user(r) for r in rows]


def update_user(user_id: UUID, role: str | None = None, department: str | None = None) -> User | None:
    sets, params = [], []
    if role is not None:
        sets.append("role = %s")
        params.append(role)
    if department is not None:
        sets.append("department = %s")
        params.append(department)
    params.append(user_id)
    with get_conn() as conn:
        row = conn.execute(
            f"UPDATE users SET {', '.join(sets)} WHERE id = %s RETURNING {_COLUMNS}", params
        ).fetchone()
    return _to_user(row) if row else None

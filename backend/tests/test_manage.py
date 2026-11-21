"""The command-line tool that creates the first admin."""
import uuid

import pytest

from app import manage, users
from app.security import verify_password


@pytest.fixture
def typed_passwords(monkeypatch):
    """Replace the hidden password prompt with a list of pre-typed answers."""
    def feed(*answers):
        queue = list(answers)
        monkeypatch.setattr(manage.getpass, "getpass", lambda prompt="": queue.pop(0))
    return feed


def email():
    return f"{uuid.uuid4().hex[:10]}@example.com"


def test_creates_an_admin(test_database, typed_passwords):
    address = email()
    typed_passwords("long-enough-pw", "long-enough-pw")
    code = manage.main(["create-user", "--email", address.upper(), "--role", "admin", "--department", "HR"])
    assert code == 0

    user, password_hash = users.get_user_with_hash(address)
    assert user.role == "admin" and user.department == "hr"
    assert verify_password("long-enough-pw", password_hash)
    assert "long-enough-pw" not in password_hash


def test_mismatched_passwords_create_nothing(test_database, typed_passwords):
    address = email()
    typed_passwords("long-enough-pw", "something-else-1")
    assert manage.main(["create-user", "--email", address]) == 1
    assert users.get_user_with_hash(address) is None


def test_short_password_is_refused(test_database, typed_passwords):
    address = email()
    typed_passwords("short")
    assert manage.main(["create-user", "--email", address]) == 1
    assert users.get_user_with_hash(address) is None


def test_duplicate_email_is_refused(test_database, typed_passwords):
    address = email()
    typed_passwords("long-enough-pw", "long-enough-pw", "long-enough-pw", "long-enough-pw")
    assert manage.main(["create-user", "--email", address]) == 0
    assert manage.main(["create-user", "--email", address]) == 1


def test_bad_email_or_department_is_refused(test_database, typed_passwords):
    assert manage.main(["create-user", "--email", "nope"]) == 1
    assert manage.main(["create-user", "--email", email(), "--department", "bad dept!"]) == 1

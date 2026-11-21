"""Small input checks shared by the API, the CLI and the ingestion code."""
import re


class ValidationFailed(ValueError):
    """An input value is not acceptable."""


_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_DEPARTMENT = re.compile(r"^[a-z0-9_-]{1,40}$")


def normalize_email(value: str) -> str:
    value = (value or "").strip().lower()
    if len(value) > 254 or not _EMAIL.match(value):
        raise ValidationFailed("Enter a valid email address.")
    return value


def normalize_department(value: str) -> str:
    """Departments are compared exactly, so we store them lowercase ('HR' becomes 'hr')."""
    value = (value or "").strip().lower()
    if not _DEPARTMENT.match(value):
        raise ValidationFailed(
            "Department must be 1-40 characters: lowercase letters, digits, '-' or '_'."
        )
    return value

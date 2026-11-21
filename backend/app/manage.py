"""Command-line tool for creating users, e.g. the first admin.

    python -m app.manage create-user --email admin@example.com --role admin --department hr

The password is typed at a hidden prompt, so it never appears in your shell history.
"""
import argparse
import getpass
import sys

from app import users
from app.validation import ValidationFailed, normalize_department, normalize_email


def create_user_command(args: argparse.Namespace) -> int:
    try:
        email = normalize_email(args.email)
        department = normalize_department(args.department)
    except ValidationFailed as exc:
        print(f"Error: {exc}")
        return 1

    password = getpass.getpass("Password (at least 8 characters): ")
    if len(password) < 8 or len(password) > 128:
        print("Error: the password must be 8 to 128 characters long.")
        return 1
    if password != getpass.getpass("Repeat password: "):
        print("Error: the passwords do not match.")
        return 1

    try:
        user = users.create_user(email, password, role=args.role, department=department)
    except users.EmailTaken:
        print("Error: an account with this email already exists.")
        return 1

    print(f"Created {user.role} {user.email} in department '{user.department}' (id {user.id}).")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.manage")
    commands = parser.add_subparsers(dest="command", required=True)

    create = commands.add_parser("create-user", help="create a user account")
    create.add_argument("--email", required=True)
    create.add_argument("--role", choices=["employee", "admin"], default="employee")
    create.add_argument("--department", default="general")

    args = parser.parse_args(argv)
    if args.command == "create-user":
        return create_user_command(args)
    return 1


if __name__ == "__main__":
    sys.exit(main())

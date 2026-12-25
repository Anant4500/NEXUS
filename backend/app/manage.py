"""Account commands, run on the machine that hosts NEXUS.

    python -m app.manage create-admin --email you@agency.gov.in --name "Your Name"
    python -m app.manage reset-password --email you@agency.gov.in
    python -m app.manage demo-users

The first administrator is created here rather than on the website, so that
on a public address nobody can claim the role by arriving first.
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys

from .core.config import get_settings
from .core.database import SessionLocal, init_database
from .core.errors import ApiError
from .services import account_service

DEMO_USERS = [
    ("ADMIN", "Asha Kulkarni", "admin@nexus.demo",
     "Approves accounts, manages users, sees every case"),
    ("INVESTIGATOR", "Rahul Deshmukh", "investigator1@nexus.demo",
     "Creates cases and uploads evidence"),
    ("INVESTIGATOR", "Meera Joshi", "investigator2@nexus.demo",
     "A second investigator, for testing teamwork"),
]


def _ask_password() -> str:
    first = getpass.getpass("New password: ")
    if first != getpass.getpass("Repeat it: "):
        raise ApiError("MISMATCH", "The two passwords are different.", 400)
    return first


def create_admin(db, args) -> str:
    user, _ = account_service.create_user(
        db, name=args.name, email=args.email, role="ADMIN",
        password=_ask_password(), must_change_password=False)
    return f"Administrator {user.email} created. You can sign in now."


def reset_password(db, args) -> str:
    user = account_service.find_by_email(db, args.email)
    if user is None or user.email in account_service.SYSTEM_EMAILS:
        raise ApiError("USER_NOT_FOUND", f"There is no account for {args.email}.", 404)
    account_service.set_password(db, user, _ask_password(), must_change_password=False)
    return f"Password changed for {user.email}. They have been signed out everywhere."


def demo_users(db, _args) -> str:
    """Create the demo accounts, or give them new passwords.

    Passwords are random and go to a file in the data folder, which is not
    part of the source code. Refused in production: demo accounts must not
    exist on the live site.
    """
    settings = get_settings()
    if settings.app_env == "production":
        raise ApiError("NOT_IN_PRODUCTION", "Demo users cannot be created in production.", 400)
    lines = ["NEXUS demo logins (for testing on this PC only)", ""]
    for role, name, email, purpose in DEMO_USERS:
        user = account_service.find_by_email(db, email)
        if user is None:
            _, password = account_service.create_user(
                db, name=name, email=email, role=role, must_change_password=False)
        else:
            user.name, user.role, user.is_active = name, role, True
            password = account_service.set_password(db, user, must_change_password=False)
        lines += [name, f"  Role:     {role}", f"  Email:    {email}",
                  f"  Password: {password}", f"  Use:      {purpose}", ""]
    lines += ["To get new passwords, run in the backend folder:",
              "  python -m app.manage demo-users", ""]
    path = os.path.join(settings.data_dir, "demo-logins.txt")
    os.makedirs(settings.data_dir, exist_ok=True)
    with open(path, "w", encoding="utf-8") as out:
        out.write("\n".join(lines))
    return f"{len(DEMO_USERS)} demo users are ready. Their logins are in {path}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.manage", description="NEXUS accounts")
    commands = parser.add_subparsers(required=True)

    cmd = commands.add_parser("create-admin", help="create an administrator")
    cmd.add_argument("--email", required=True)
    cmd.add_argument("--name", required=True)
    cmd.set_defaults(run=create_admin)

    cmd = commands.add_parser("reset-password", help="set a new password for a user")
    cmd.add_argument("--email", required=True)
    cmd.set_defaults(run=reset_password)

    cmd = commands.add_parser("demo-users", help="create or renew the demo logins")
    cmd.set_defaults(run=demo_users)

    args = parser.parse_args(argv)
    if not init_database():
        print("The database is not reachable. Check the settings.", file=sys.stderr)
        return 1
    with SessionLocal() as db:
        try:
            print(args.run(db, args))
        except ApiError as exc:
            print(exc.message, file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

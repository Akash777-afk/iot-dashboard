"""Create a dashboard login, reset a password, or list accounts.

Run from the backend/ folder (you'll be asked for the password; it's never echoed):
    .venv\\Scripts\\python -m scripts.create_user admin@tierone.io --name "Akash" --role admin
    .venv\\Scripts\\python -m scripts.create_user admin@tierone.io --reset-password
    .venv\\Scripts\\python -m scripts.create_user admin@tierone.io --disable
    .venv\\Scripts\\python -m scripts.create_user --list

Roles: admin and operator can change devices; viewer is read-only.
"""

import argparse
import getpass
import sys

from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from app.database import Base, SessionLocal, engine
from app.models import ROLES, User
from app.security import hash_password, password_problem


def ask_password(from_stdin: bool) -> str:
    if from_stdin:
        password = sys.stdin.readline().rstrip("\r\n")
    else:
        password = getpass.getpass("Password: ")
        if getpass.getpass("Repeat password: ") != password:
            sys.exit("Passwords don't match — nothing changed.")
    if problem := password_problem(password):
        sys.exit(problem)
    return password


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("username", nargs="?", help="user ID used to sign in (e.g. an email address)")
    parser.add_argument("--name", help="display name shown in the dashboard header")
    parser.add_argument("--role", choices=ROLES, default="operator")
    parser.add_argument("--reset-password", action="store_true", help="set a new password for an existing user")
    parser.add_argument("--disable", action="store_true", help="block an existing user from signing in")
    parser.add_argument("--enable", action="store_true", help="re-allow a disabled user")
    parser.add_argument("--list", action="store_true", help="list all users")
    parser.add_argument("--password-stdin", action="store_true", help="read the password from stdin (for scripts)")
    args = parser.parse_args()

    try:
        Base.metadata.create_all(engine, tables=[User.__table__])
    except OperationalError as exc:
        sys.exit(f"Could not connect to the database — is PostgreSQL running and backend/.env correct?\n{exc.orig}")

    with SessionLocal() as db:
        if args.list:
            users = db.scalars(select(User).order_by(User.username)).all()
            if not users:
                print("No users yet.")
            for u in users:
                state = "active" if u.is_active else "DISABLED"
                last = u.last_login_at.strftime("%Y-%m-%d %H:%M") if u.last_login_at else "never"
                print(f"{u.username:<36} {u.role:<9} {state:<9} last login: {last}   ({u.full_name})")
            return 0

        if not args.username:
            parser.error("username is required (or use --list)")
        username = args.username.strip().lower()
        if not username or len(username) > 64:
            sys.exit("User ID must be 1–64 characters.")
        user = db.scalar(select(User).where(User.username == username))

        if args.reset_password or args.disable or args.enable:
            if user is None:
                sys.exit(f"No user {username!r}.")
            if args.reset_password:
                user.password_hash = hash_password(ask_password(args.password_stdin))
            if args.disable or args.enable:
                user.is_active = bool(args.enable)
            db.commit()
            print(f"Updated {username}.")
            return 0

        if user is not None:
            sys.exit(f"User {username!r} already exists. Use --reset-password to change the password.")
        password = ask_password(args.password_stdin)
        db.add(
            User(
                username=username,
                full_name=(args.name or username.split("@")[0]).strip(),
                role=args.role,
                password_hash=hash_password(password),
            )
        )
        db.commit()
        print(f"Created {args.role} {username}.")
        return 0


if __name__ == "__main__":
    sys.exit(main())

import argparse
import asyncio
import getpass
import sys

from sqlalchemy import select

from app.core.config import settings
from app.core.security import hash_password
from app.db.session import SessionLocal, engine
from app.models.entities import User
from app.services.audit import add_audit_log


async def reset_password(username: str, password: str, *, from_env: bool) -> bool:
    async with SessionLocal() as session:
        user = await session.scalar(select(User).where(User.username == username))
        if user is None:
            return False
        user.password_hash = hash_password(password)
        add_audit_log(
            session,
            None,
            "reset_password",
            "user",
            user.id,
            detail={
                "username": user.username,
                "source": "environment" if from_env else "interactive",
            },
        )
        await session.commit()
        return True


async def main() -> int:
    parser = argparse.ArgumentParser(description="AI Smart Inspection administration CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)
    reset_parser = subparsers.add_parser(
        "reset-password", help="Reset an existing user's password"
    )
    reset_parser.add_argument("username", help="Existing login name")
    reset_parser.add_argument(
        "--from-env",
        action="store_true",
        help="Use INITIAL_ADMIN_PASSWORD from the active .env or environment",
    )
    args = parser.parse_args()

    if args.command == "reset-password":
        if args.from_env:
            password = settings.initial_admin_password
            if not password:
                print("INITIAL_ADMIN_PASSWORD is not configured", file=sys.stderr)
                return 2
        else:
            password = getpass.getpass("New password: ")
            confirmation = getpass.getpass("Confirm new password: ")
            if password != confirmation:
                print("Passwords do not match", file=sys.stderr)
                return 2
            if len(password) < 8:
                print("Password must contain at least 8 characters", file=sys.stderr)
                return 2
        updated = await reset_password(
            args.username, password, from_env=args.from_env
        )
        if not updated:
            print(f"User not found: {args.username}", file=sys.stderr)
            return 1
        print(f"Password updated for user: {args.username}")
        return 0
    return 0


async def run() -> int:
    try:
        return await main()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    exit_code = asyncio.run(run())
    raise SystemExit(exit_code)


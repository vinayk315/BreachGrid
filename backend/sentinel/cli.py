"""Command line: first setup, running the service, and user management."""

import argparse
import sys

import uvicorn
from pydantic import ValidationError

from sentinel.audit import service as audit
from sentinel.identity.rules import Role
from sentinel.identity.service import Identity, UserError
from sentinel.main import create_app
from sentinel.platform.database import Database
from sentinel.platform.logs import configure_logging
from sentinel.platform.settings import Settings


def main(arguments: list[str] | None = None) -> int:
    options = _parser().parse_args(arguments)
    try:
        settings = Settings()
    except ValidationError as error:
        for item in error.errors():
            print(f"Cannot start: {item['msg'].removeprefix('Value error, ')}", file=sys.stderr)
        return 2
    if options.command == "serve":
        return _serve(settings)

    database = Database(settings.database_path)
    try:
        if options.command == "setup":
            database.migrate()
        elif not database.is_ready():
            print("The database is missing or out of date. Run: sentinel setup", file=sys.stderr)
            return 1
        return _run(options, database)
    except UserError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except EOFError:
        print("Nobody is here to answer. Pass --email and --name.", file=sys.stderr)
        return 1
    finally:
        database.close()


def _run(options: argparse.Namespace, database: Database) -> int:
    identity = Identity(database)
    match options.command:
        case "setup":
            if identity.list_users():
                print("The database is up to date. Users already exist, so none was added.")
                return 0
            email = options.email or input("Your email: ")
            name = options.name or input("Your name: ")
            _show_password(email, identity.add_user(email, name, Role.ADMIN))
        case "add-user":
            _show_password(options.email, identity.add_user(options.email, options.name, Role(options.role)))
        case "reset-password":
            _show_password(options.email, identity.reset_password(options.email))
        case "disable-user" | "enable-user":
            identity.set_disabled(options.email, options.command == "disable-user")
            print("Done.")
        case "list-users":
            for user in identity.list_users():
                print(f"{user.email:<40} {user.role:<8} {'disabled' if user.disabled else 'active'}")
        case "verify-audit":
            with database.read() as connection:
                broken = audit.verify(connection)
            if broken is not None:
                print(f"The audit log was changed at entry {broken}.", file=sys.stderr)
                return 1
            print("The audit log is intact.")
    return 0


def _serve(settings: Settings) -> int:
    database = Database(settings.database_path)
    ready = database.is_ready()
    database.close()
    if not ready:
        print("The database is missing or out of date. Run: sentinel setup", file=sys.stderr)
        return 1
    configure_logging()
    print(f"SENTINEL-X is running at http://{settings.host}:{settings.port}  (press Ctrl+C to stop)")
    uvicorn.run(
        create_app(settings),
        host=settings.host,
        port=settings.port,
        workers=1,
        access_log=False,
        log_config=None,
        server_header=False,
        proxy_headers=bool(settings.trusted_proxy),
        forwarded_allow_ips=settings.trusted_proxy or None,
    )
    return 0


def _show_password(email: str, password: str) -> None:
    print(f"\n  Email:     {email.strip().lower()}\n  Password:  [REDACTED]\n")
    print("A new password was generated. Share credentials through a secure channel and rotate if exposed.")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sentinel", description="SENTINEL-X")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("serve", help="run the service")
    commands.add_parser("list-users", help="show all users")
    commands.add_parser("verify-audit", help="check the audit log for changes")
    for name, text in (
        ("setup", "create or update the database and the first administrator"),
        ("add-user", "add a user"),
        ("reset-password", "give a user a new password and end their sessions"),
        ("disable-user", "block a user and end their sessions"),
        ("enable-user", "unblock a user"),
    ):
        command = commands.add_parser(name, help=text)
        # setup asks for what is missing, and only when there is no user yet.
        command.add_argument("--email", required=name != "setup")
        if name in {"setup", "add-user"}:
            command.add_argument("--name", required=name != "setup")
        if name == "add-user":
            command.add_argument("--role", required=True, choices=[role.value for role in Role])
    return parser

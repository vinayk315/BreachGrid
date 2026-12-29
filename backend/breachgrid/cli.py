"""Command line: first setup, running the service, and user management."""

import argparse
import getpass
import os
import secrets
import sys
from pathlib import Path

import uvicorn
from pydantic import ValidationError

from breachgrid.alerts.service import Alerts, SourceError
from breachgrid.audit import service as audit
from breachgrid.identity.rules import Role
from breachgrid.identity.service import Identity, UserError
from breachgrid.main import create_app, open_database
from breachgrid.platform.database import Database
from breachgrid.platform.events import EventBus
from breachgrid.platform.logs import configure_logging
from breachgrid.platform.metrics import serve_metrics
from breachgrid.platform.settings import Settings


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

    database = open_database(settings)
    try:
        if options.command == "setup":
            database.migrate()
        elif not database.is_ready():
            print("The database is missing or out of date. Run: breachgrid setup", file=sys.stderr)
            return 1
        return _run(options, database)
    except (UserError, SourceError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except EOFError:
        print(
            "Nobody is here to answer. Pass --email and --name, and set BREACHGRID_NEW_PASSWORD.",
            file=sys.stderr,
        )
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
            identity.add_user(email, name, Role.ADMIN, _new_password())
            print(f"Done. Sign in as {email.strip().lower()}.")
        case "add-user":
            # People who use company sign-in get a random password that nobody knows.
            password = secrets.token_urlsafe(32) if options.sso else _new_password()
            identity.add_user(options.email, options.name, Role(options.role), password)
            print("Done.")
        case "reset-password":
            identity.reset_password(options.email, _new_password())
            print("Done. Their open sessions have ended.")
        case "disable-user" | "enable-user":
            identity.set_disabled(options.email, options.command == "disable-user")
            print("Done.")
        case "list-users":
            for user in identity.list_users():
                print(f"{user.email:<40} {user.role:<8} {'disabled' if user.disabled else 'active'}")
        case "add-source":
            _, key = Alerts(database, EventBus()).add_source(options.name)
            print(f"\n  Source:  {options.name}\n  Key:     {key}\n")
            print("Save this key now. It is not stored and cannot be shown again.")
        case "list-sources":
            for source in Alerts(database, EventBus()).list_sources():
                print(f"{source.name:<40} {'disabled' if source.disabled else 'active'}")
        case "disable-source":
            Alerts(database, EventBus()).disable_source(options.name)
            print("Done.")
        case "backup":
            if database.is_postgresql:
                raise UserError("use pg_dump for PostgreSQL: see docs/OPERATIONS.md")
            target = Path(options.to)
            if target.exists():
                raise UserError(f"{target} already exists")
            database.backup(target)
            print(f"Saved to {target}. To restore, stop the service and put this file at {database.path}.")
        case "verify-audit":
            with database.read() as connection:
                broken = audit.verify(connection)
            if broken is not None:
                print(f"The audit log was changed at entry {broken}.", file=sys.stderr)
                return 1
            print("The audit log is intact.")
    return 0


def _serve(settings: Settings) -> int:
    database = open_database(settings)
    ready = database.is_ready()
    database.close()
    if not ready:
        print("The database is missing or out of date. Run: breachgrid setup", file=sys.stderr)
        return 1
    configure_logging()
    print(f"BreachGrid is running at http://{settings.host}:{settings.port}  (press Ctrl+C to stop)")
    app = create_app(settings)
    if settings.metrics_port:
        serve_metrics(app.state.metrics, settings.metrics_port)
    uvicorn.run(
        app,
        host=settings.host,
        port=settings.port,
        workers=1,
        access_log=False,
        log_config=None,
        server_header=False,
        timeout_graceful_shutdown=2,  # open streams would otherwise keep the process alive
        proxy_headers=bool(settings.trusted_proxy),
        forwarded_allow_ips=settings.trusted_proxy or None,
    )
    return 0


def _new_password() -> str:
    """Asks for a password without showing it. BREACHGRID_NEW_PASSWORD answers for scripts."""
    prepared = os.environ.get("BREACHGRID_NEW_PASSWORD")
    if prepared:
        return prepared
    print("Choose a password of at least 12 characters. A short sentence works well. It stays hidden.")
    password = getpass.getpass("Password: ")
    if getpass.getpass("Type it again: ") != password:
        raise UserError("the two passwords are different")
    return password


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="breachgrid", description="BreachGrid")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("serve", help="run the service")
    commands.add_parser("list-users", help="show all users")
    commands.add_parser("verify-audit", help="check the audit log for changes")
    commands.add_parser("list-sources", help="show all alert sources")
    for name, text in (
        ("add-source", "allow a system to send alerts, and show its key once"),
        ("disable-source", "refuse alerts from a source"),
    ):
        commands.add_parser(name, help=text).add_argument("--name", required=True)
    commands.add_parser("backup", help="save a copy of the database").add_argument("--to", required=True)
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
            command.add_argument(
                "--sso", action="store_true", help="no password: this person uses company sign-in"
            )
    return parser

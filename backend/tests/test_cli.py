import re

import pytest

from sentinel import cli


@pytest.fixture
def run(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SENTINEL_DATA_DIR", str(tmp_path / "cli data"))

    def _run(*arguments: str) -> tuple[int, str]:
        code = cli.main(list(arguments))
        captured = capsys.readouterr()
        return code, captured.out + captured.err

    return _run


SETUP = ("setup", "--email", "Admin@example.com", "--name", "Admin")


def test_setup_creates_one_administrator_once(run):
    code, output = run(*SETUP)
    assert code == 0
    assert re.search(r"Password:  \S{24}", output)
    code, output = run(*SETUP)
    assert (code, "Password" in output) == (0, False)


def test_setup_asks_for_what_is_missing(run, monkeypatch):
    answers = iter(["not an email", "Sam", "sam@example.com", "Sam"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    assert run("setup")[0] == 1, "a bad address is refused"
    assert "Password" in run("setup")[1], "and setup can be repeated"
    assert "none was added" in run("setup")[1], "a finished setup asks nothing"


def test_setup_without_a_keyboard_explains_itself(run, monkeypatch):
    def nobody(_):
        raise EOFError

    monkeypatch.setattr("builtins.input", nobody)
    code, output = run("setup")
    assert code == 1
    assert "--email" in output


def test_managing_users(run):
    run(*SETUP)
    email = ("--email", "sam@example.com")
    assert run("add-user", *email, "--name", "Sam", "--role", "viewer")[0] == 0
    assert "already exists" in run("add-user", *email, "--name", "Sam", "--role", "viewer")[1]
    assert "Password" in run("reset-password", *email)[1]
    assert run("disable-user", *email)[0] == 0
    assert re.search(r"sam@example.com\s+viewer\s+disabled", run("list-users")[1])
    assert run("enable-user", *email)[0] == 0
    assert "does not exist" in run("disable-user", "--email", "no@example.com")[1]
    assert "not an email" in run("add-user", "--email", "sam", "--name", "Sam", "--role", "viewer")[1]
    assert "name is required" in run("add-user", "--email", "x@y.z", "--name", " ", "--role", "viewer")[1]
    assert "intact" in run("verify-audit")[1]


def test_commands_explain_a_missing_database(run):
    for command in ("serve", "list-users"):
        code, output = run(command)
        assert code == 1
        assert "sentinel setup" in output


def test_unsafe_settings_are_explained(run, monkeypatch):
    monkeypatch.setenv("SENTINEL_HOST", "0.0.0.0")
    code, output = run("serve")
    assert code == 2
    assert "refusing to listen" in output


def test_serve_starts_one_worker_without_trusting_proxies(run, monkeypatch):
    run(*SETUP)
    started = {}
    monkeypatch.setattr(cli.uvicorn, "run", lambda app, **options: started.update(options))
    monkeypatch.setattr(cli, "configure_logging", lambda: None)
    assert run("serve")[0] == 0
    assert (started["host"], started["workers"], started["proxy_headers"]) == ("127.0.0.1", 1, False)

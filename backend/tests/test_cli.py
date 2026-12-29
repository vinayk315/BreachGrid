import re

import pytest

from breachgrid import cli


@pytest.fixture
def run(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("BREACHGRID_DATA_DIR", str(tmp_path / "cli data"))

    def _run(*arguments: str) -> tuple[int, str]:
        code = cli.main(list(arguments))
        captured = capsys.readouterr()
        return code, captured.out + captured.err

    return _run


SETUP = ("setup", "--email", "Admin@example.com", "--name", "Admin")
SECRET = "green tea at four"


@pytest.fixture
def typed(monkeypatch):
    """Answers for the hidden password prompt."""
    answers = [SECRET, SECRET]
    monkeypatch.setattr(cli.getpass, "getpass", lambda _: answers.pop(0))
    return answers


def test_setup_creates_one_administrator_once(run, typed):
    code, output = run(*SETUP)
    assert code == 0
    assert "Sign in as admin@example.com" in output
    assert SECRET not in output
    code, output = run(*SETUP)
    assert code == 0
    assert "none was added" in output


def test_setup_asks_again_after_a_mistake(run, typed, monkeypatch):
    answers = iter(["not an email", "Sam", "sam@example.com", "Sam", "sam@example.com", "Sam"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    assert "not an email" in run("setup")[1]
    typed[:] = [SECRET, "something else"]
    assert "different" in run("setup")[1]
    typed[:] = [SECRET, SECRET]
    assert "Sign in as sam" in run("setup")[1]
    assert "none was added" in run("setup")[1]


def test_setup_without_a_keyboard_explains_itself(run, monkeypatch):
    def nobody(_):
        raise EOFError

    monkeypatch.setattr("builtins.input", nobody)
    code, output = run("setup")
    assert code == 1
    assert "BREACHGRID_NEW_PASSWORD" in output


@pytest.mark.parametrize(
    "weak",
    ["short", "x" * 300, "aaaaaaaaaaaaaaa", "administrator 77", "my password is long", "1234567890123"],
)
def test_weak_passwords_are_refused(run, monkeypatch, weak):
    monkeypatch.setenv("BREACHGRID_NEW_PASSWORD", weak)
    code, output = run("setup", "--email", "administrator@example.com", "--name", "Admin")
    assert code == 1
    assert "too easy to guess" in output
    assert weak not in output


def test_managing_users(run, monkeypatch):
    monkeypatch.setenv("BREACHGRID_NEW_PASSWORD", SECRET)
    run(*SETUP)
    email = ("--email", "sam@example.com")
    assert run("add-user", *email, "--name", "Sam", "--role", "viewer")[0] == 0
    assert "already exists" in run("add-user", *email, "--name", "Sam", "--role", "viewer")[1]
    assert run("reset-password", *email)[0] == 0
    assert run("disable-user", *email)[0] == 0
    assert re.search(r"sam@example.com\s+viewer\s+disabled", run("list-users")[1])
    assert run("enable-user", *email)[0] == 0
    assert "does not exist" in run("disable-user", "--email", "no@example.com")[1]
    assert "not an email" in run("add-user", "--email", "sam", "--name", "Sam", "--role", "viewer")[1]
    assert "name is required" in run("add-user", "--email", "x@y.z", "--name", " ", "--role", "viewer")[1]
    assert "intact" in run("verify-audit")[1]


def test_managing_sources(run, monkeypatch):
    monkeypatch.setenv("BREACHGRID_NEW_PASSWORD", SECRET)
    run(*SETUP)
    assert re.search(r"Key:\s+bg_\S{43}", run("add-source", "--name", "Wazuh")[1])
    assert "already exists" in run("add-source", "--name", "Wazuh")[1]
    assert run("disable-source", "--name", "Wazuh")[0] == 0
    assert re.search(r"Wazuh\s+disabled", run("list-sources")[1])
    assert "no source" in run("disable-source", "--name", "Nope")[1]


def test_backup_can_be_restored(run, monkeypatch, tmp_path):
    monkeypatch.setenv("BREACHGRID_NEW_PASSWORD", SECRET)
    run(*SETUP)
    copy = tmp_path / "copy.db"
    assert run("backup", "--to", str(copy))[0] == 0
    assert "already exists" in run("backup", "--to", str(copy))[1]
    monkeypatch.setenv("BREACHGRID_DATA_DIR", str(tmp_path / "restored"))
    assert run("list-users")[0] == 1
    (tmp_path / "restored").mkdir()
    copy.rename(tmp_path / "restored" / "breachgrid.db")
    assert "admin@example.com" in run("list-users")[1]
    assert "intact" in run("verify-audit")[1]


def test_commands_explain_a_missing_database(run):
    for command in ("serve", "list-users"):
        code, output = run(command)
        assert code == 1
        assert "breachgrid setup" in output


def test_unsafe_settings_are_explained(run, monkeypatch):
    monkeypatch.setenv("BREACHGRID_HOST", "0.0.0.0")
    code, output = run("serve")
    assert code == 2
    assert "refusing to listen" in output


def test_serve_starts_one_worker_without_trusting_proxies(run, typed, monkeypatch):
    run(*SETUP)
    started = {}
    monkeypatch.setattr(cli.uvicorn, "run", lambda app, **options: started.update(options))
    monkeypatch.setattr(cli, "configure_logging", lambda: None)
    assert run("serve")[0] == 0
    assert (started["host"], started["workers"], started["proxy_headers"]) == ("127.0.0.1", 1, False)

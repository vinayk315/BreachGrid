"""Sign-in, sessions and the attacks listed in docs/SECURITY-DESIGN.md."""

import sqlite3
from datetime import timedelta

import pytest

from breachgrid.identity import service
from breachgrid.identity.access import COOKIE
from breachgrid.identity.rules import ABSOLUTE_LIMIT, IDLE_LIMIT, Role, token_hash
from breachgrid.platform.clock import now

URL = "/api/v1/session"


def attempt(client, email="analyst@example.com", password="wrong", **options):
    return client.post(URL, json={"email": email, "password": password}, **options)


@pytest.fixture
def travel(monkeypatch):
    def _travel(delta: timedelta) -> None:
        moment = now() + delta
        monkeypatch.setattr(service, "now", lambda: moment)

    return _travel


def test_sign_in_and_out(client, sign_in):
    csrf = sign_in()
    session = client.get(URL)
    assert session.json()["user"]["role"] == "analyst"
    assert session.json()["csrf_token"] == csrf
    assert client.delete(URL, headers={"X-CSRF-Token": csrf}).status_code == 204
    assert client.get(URL).status_code == 401


def test_email_ignores_case_and_spaces(identity, passwords):
    assert identity.sign_in(" Analyst@Example.com ", passwords[Role.ANALYST], "a") is not None


def test_cookie_is_locked_down(client, passwords):
    cookie = attempt(client, password=passwords[Role.ANALYST]).headers["set-cookie"]
    assert cookie.startswith(f"{COOKIE}=")
    for attribute in ("HttpOnly", "Secure", "SameSite=strict", "Path=/"):
        assert attribute in cookie
    assert "Domain" not in cookie


def test_unknown_user_and_wrong_password_look_the_same(client, passwords):
    known, unknown = attempt(client).json(), attempt(client, email="nobody@example.com").json()
    known.pop("request_id"), unknown.pop("request_id")
    assert known == unknown
    assert known["status"] == 401


def test_unknown_user_costs_the_same_password_check(identity, passwords, monkeypatch):
    checked = []
    monkeypatch.setattr(identity, "_matches", lambda stored, _: checked.append(stored) or False)
    identity.sign_in("nobody@example.com", "x", "a")
    identity.sign_in("analyst@example.com", "x", "a")
    assert len(checked) == 2
    assert all(stored.startswith("$argon2id$") for stored in checked)


def test_guessing_one_account_is_limited(client, passwords):
    codes = [attempt(client).status_code for _ in range(11)]
    assert codes == [401] * 10 + [429]
    blocked = attempt(client, password=passwords[Role.ANALYST])
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0


def test_guessing_many_accounts_from_one_address_is_limited(client):
    codes = [attempt(client, email=f"user{i}@example.com").status_code for i in range(31)]
    assert codes == [401] * 30 + [429]


def test_success_clears_the_account_limit(client, passwords):
    for _ in range(2):
        for _ in range(9):
            assert attempt(client).status_code == 401
        assert attempt(client, password=passwords[Role.ANALYST]).status_code == 200


@pytest.mark.sqlite_only
def test_session_token_is_not_stored(client, sign_in, database):
    sign_in()
    token = client.cookies[COOKIE]
    stored = b"".join(
        file.read_bytes() for file in database.path.parent.iterdir() if file.suffix != ".db-shm"
    )
    assert token_hash(token).encode() in stored
    assert token.encode() not in stored


def test_session_ends_when_idle(client, sign_in, travel):
    sign_in()
    travel(IDLE_LIMIT - timedelta(seconds=5))
    assert client.get(URL).status_code == 200
    travel(IDLE_LIMIT * 2 - timedelta(seconds=30))
    assert client.get(URL).status_code == 200, "activity extends the session"
    travel(IDLE_LIMIT * 3)
    assert client.get(URL).status_code == 401


def test_session_ends_after_twelve_hours_even_when_active(client, sign_in, travel):
    sign_in()
    for minutes in range(25, 12 * 60, 25):
        travel(timedelta(minutes=minutes))
        assert client.get(URL).status_code == 200
    travel(ABSOLUTE_LIMIT + timedelta(seconds=1))
    assert client.get(URL).status_code == 401


def test_disabling_a_user_ends_their_session(client, sign_in, identity, passwords):
    sign_in()
    identity.set_disabled("analyst@example.com", True)
    assert client.get(URL).status_code == 401
    assert attempt(client, password=passwords[Role.ANALYST]).status_code == 401
    identity.set_disabled("analyst@example.com", False)
    assert client.get(URL).status_code == 401, "enabling must not revive the old session"
    assert attempt(client, password=passwords[Role.ANALYST]).status_code == 200


def test_password_reset_ends_sessions_and_old_password(client, sign_in, identity, passwords):
    sign_in()
    new = "another long sentence"
    identity.reset_password("analyst@example.com", new)
    assert client.get(URL).status_code == 401
    assert attempt(client, password=passwords[Role.ANALYST]).status_code == 401
    assert attempt(client, password=new).status_code == 200


@pytest.mark.parametrize("headers", [{}, {"X-CSRF-Token": "0" * 64}, {"X-CSRF-Token": "é".encode()}])
def test_writes_need_the_csrf_token(client, sign_in, headers):
    sign_in()
    assert client.delete(URL, headers=headers).status_code == 403
    assert client.get(URL).status_code == 200


def test_csrf_token_of_another_session_is_refused(client, sign_in):
    other = sign_in(Role.VIEWER)
    sign_in(Role.ANALYST)
    assert client.delete(URL, headers={"X-CSRF-Token": other}).status_code == 403


@pytest.mark.parametrize("site", ["cross-site", "same-site"])
def test_other_sites_cannot_sign_someone_in(client, passwords, site):
    response = attempt(client, password=passwords[Role.ANALYST], headers={"Sec-Fetch-Site": site})
    assert response.status_code == 403


def test_form_posts_are_refused(client, passwords):
    body = f'{{"email":"analyst@example.com","password":"{passwords[Role.ANALYST]}"}}'
    assert client.post(URL, content=body, headers={"Content-Type": "text/plain"}).status_code == 422


def test_rejected_input_is_not_repeated(client):
    response = client.post(URL, json={"email": "a@b.c", "password": "s3cret" * 100, "extra": "s3cret"})
    assert response.status_code == 422
    assert "s3cret" not in response.text


@pytest.mark.sqlite_only
def test_deleting_a_user_row_deletes_sessions(client, sign_in, database):
    sign_in()
    with sqlite3.connect(database.path) as raw:
        raw.execute("PRAGMA foreign_keys = ON")
        raw.execute("DELETE FROM users")
        assert raw.execute("SELECT count(*) FROM sessions").fetchone() == (0,)
    raw.close()

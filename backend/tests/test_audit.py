"""R9: each change has an entry, and changing history is detected."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy.exc import IntegrityError

from breachgrid.audit import service as audit
from breachgrid.identity.rules import Role


def test_sign_in_is_recorded(client, sign_in, database):
    sign_in(Role.ADMIN)
    entries = client.get("/api/v1/audit", params={"limit": 1}).json()
    assert entries[0]["action"] == "session.started"
    assert entries[0]["detail"] == {"address": "testclient", "method": "password"}
    older = client.get("/api/v1/audit", params={"before": entries[0]["seq"]}).json()
    assert [entry["action"] for entry in older] == ["user.created"] * 3


def test_failed_sign_in_does_not_record_what_was_typed(client, database):
    client.post("/api/v1/session", json={"email": "hunter2@typed.wrong", "password": "x"})
    with database.read() as connection:
        entry = audit.recent(connection, 1)[0]
    assert (entry.action, entry.subject) == ("session.refused", "unknown")
    assert "hunter2" not in entry.detail


def test_a_failed_change_leaves_no_entry(database):
    def fail() -> None:
        with database.write() as connection:
            audit.record(connection, "system", "x", "x")
            raise RuntimeError

    with pytest.raises(RuntimeError):
        fail()
    with database.read() as connection:
        assert audit.recent(connection, 1) == []


def test_parallel_writers_keep_one_chain(database):
    def write(number: int) -> None:
        with database.write() as connection:
            audit.record(connection, "system", "test", str(number))

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(write, range(80)))
    with database.read() as connection:
        assert len(audit.recent(connection, 200)) == 80
        assert audit.verify(connection) is None


def test_the_application_cannot_edit_history(database):
    with database.write() as connection:
        audit.record(connection, "system", "test", "1")
    for statement in ("UPDATE audit_log SET actor = 'x'", "DELETE FROM audit_log"):
        with pytest.raises(IntegrityError, match="append only"), database.write() as connection:
            connection.exec_driver_sql(statement)


@pytest.mark.sqlite_only
@pytest.mark.parametrize(
    "tampering",
    [
        "UPDATE audit_log SET actor = 'someone' WHERE seq = 2",
        "UPDATE audit_log SET at = '2020-01-01T00:00:00.000000Z' WHERE seq = 2",
        "DELETE FROM audit_log WHERE seq = 2",
    ],
)
def test_editing_the_file_directly_is_detected(database, tampering):
    for number in range(3):
        with database.write() as connection:
            audit.record(connection, "system", "test", str(number))
    raw = sqlite3.connect(database.path)
    raw.executescript(f"DROP TRIGGER audit_no_update; DROP TRIGGER audit_no_delete; {tampering};")
    raw.close()
    with database.read() as connection:
        assert audit.verify(connection) in (2, 3)

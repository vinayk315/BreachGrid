"""Rules that PostgreSQL enforces in its own way. Everything else is covered by running all tests on it."""

import pytest
from sqlalchemy.exc import IntegrityError

from breachgrid.audit import service as audit
from breachgrid.demo import load_sample_office
from breachgrid.platform.database import MIGRATIONS
from tests.conftest import POSTGRESQL
from tests.test_platform import SCHEMA

needs_postgresql = pytest.mark.skipif(not POSTGRESQL, reason="set TEST_POSTGRESQL_URL")


def test_the_migration_is_the_contract():
    contract = SCHEMA.with_name("schema.postgresql.sql").read_text(encoding="utf-8")
    migration = MIGRATIONS / "versions" / "0001_initial.postgresql.sql"
    assert migration.read_text(encoding="utf-8") == contract


def test_both_contracts_have_the_same_tables():
    def tables(name: str) -> list[str]:
        text = SCHEMA.with_name(name).read_text(encoding="utf-8")
        return [line.split()[2] for line in text.splitlines() if line.startswith("CREATE TABLE")]

    assert tables("schema.sql") == tables("schema.postgresql.sql")


@needs_postgresql
@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE audit_log SET actor = 'x'",
        "DELETE FROM audit_log",
        "TRUNCATE audit_log",
        "UPDATE spaces SET kind = 'floor' WHERE kind = 'room'",
        "UPDATE spaces SET parent_id = NULL WHERE kind = 'room'",
        "UPDATE assets SET room_id = (SELECT id FROM spaces WHERE kind = 'floor' LIMIT 1)",
        "UPDATE assets SET hostname = 'SRV-DB-01' WHERE hostname = 'srv-files-01'",
        "INSERT INTO spaces(id, kind, name, width, depth, height) VALUES ('x', 'room', 'x', 1, 1, 1)",
    ],
)
def test_the_database_refuses(database, statement):
    with database.write() as connection:
        load_sample_office(connection)
        audit.record(connection, "system", "test", "1")
    with pytest.raises(IntegrityError), database.write() as connection:
        connection.exec_driver_sql(statement)

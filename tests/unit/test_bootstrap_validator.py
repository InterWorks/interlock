"""The bootstrap validator checks every control table with a single metadata query."""

from types import SimpleNamespace
from typing import Any, cast

from src.infrastructure.databases.errors import DRIVER_ERRORS
from src.infrastructure.databases.snowflake.bootstrap_validator import BootstrapValidator
from src.infrastructure.persistence.control_schema import ControlSchema
from src.infrastructure.persistence.schema_model import (
    ColumnSpec,
    ColumnType,
    SchemaSpec,
    TableSpec,
)


def _spec() -> SchemaSpec:
    return SchemaSpec(tables=(
        TableSpec(name="ALPHA", columns=(ColumnSpec("ID", ColumnType.STRING, primary_key=True),)),
        TableSpec(name="BETA", columns=(
            ColumnSpec("ID", ColumnType.STRING, primary_key=True),
            ColumnSpec("NAME", ColumnType.STRING),
        ), required_columns=("ID", "NAME")),
    ))


class _Cursor:
    """Records statements and answers the metadata query from a fixed column list."""

    def __init__(self, column_rows, fail_on=None):
        self.statements = []
        self._column_rows = column_rows
        self._fail_on = fail_on
        self._rows = []

    def execute(self, sql, _params=None):
        """Record the statement and stage its result rows."""
        self.statements.append(sql)
        if self._fail_on and self._fail_on in sql:
            raise DRIVER_ERRORS[0]("boom")
        if "INFORMATION_SCHEMA.COLUMNS" in sql:
            self._rows = self._column_rows
        elif sql.startswith("SHOW"):
            self._rows = [("exists",)]
        else:
            self._rows = []

    def fetchone(self):
        """Return the first staged row."""
        return self._rows[0] if self._rows else None

    def fetchall(self):
        """Return all staged rows."""
        return self._rows


def _validator(cursor):
    conn = SimpleNamespace(cursor=lambda: cursor)
    return BootstrapValidator(
        cast(Any, conn), ControlSchema("APP_DB", "CORE"), _spec())


def test_all_tables_are_checked_with_one_metadata_query():
    """Two tables cost one INFORMATION_SCHEMA query, not a SHOW and DESCRIBE per table."""
    cursor = _Cursor([("ALPHA", "ID"), ("BETA", "ID"), ("BETA", "NAME")])

    passed, results = _validator(cursor).validate_all()

    assert passed
    assert [r.passed for r in results if r.name.startswith("Table:")] == [True, True]
    assert sum("INFORMATION_SCHEMA.COLUMNS" in s for s in cursor.statements) == 1
    assert not any(s.startswith("DESCRIBE") for s in cursor.statements)


def test_missing_table_and_missing_column_are_reported():
    """A table that is absent and one with a missing column both fail with clear messages."""
    cursor = _Cursor([("BETA", "ID")])

    passed, results = _validator(cursor).validate_all()
    messages = {r.name: r.message for r in results if r.name.startswith("Table:")}

    assert not passed
    assert "does not exist" in messages["Table: ALPHA"]
    assert "missing columns: NAME" in messages["Table: BETA"]


def test_metadata_query_failure_fails_every_table_instead_of_raising():
    """A driver failure is reported per table, so the status call still answers."""
    cursor = _Cursor([], fail_on="INFORMATION_SCHEMA")

    passed, results = _validator(cursor).validate_all()
    table_results = [r for r in results if r.name.startswith("Table:")]

    assert not passed
    assert len(table_results) == 2
    assert all("Error checking" in r.message for r in table_results)

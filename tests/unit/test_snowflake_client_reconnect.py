"""An expired Snowflake session is replaced by a fresh connection instead of failing forever."""

from types import SimpleNamespace

from src.infrastructure.databases.snowflake import snowflake_client
from src.infrastructure.databases.snowflake.snowflake_client import SnowflakeClient

DriverError = snowflake_client._DRIVER_ERRORS[0]  # pylint: disable=protected-access
_EXPIRED = "390114 (08001): Authentication token has expired. The user must authenticate again."


class _Cursor:
    """Fails with the given message, or returns one row."""

    def __init__(self, fail_with):
        self._fail_with = fail_with

    def execute(self, _sql, _params=None):
        """Raise a driver error when told to, like a dead session would."""
        if self._fail_with:
            raise DriverError(self._fail_with)

    def fetchall(self):
        """Return a single row."""
        return [{"ANSWER": 1}]


class _Connection:
    def __init__(self, fail_with=None):
        self.fail_with = fail_with
        self.closed = False

    def cursor(self, *_args):
        """Return a cursor that behaves according to this connection's health."""
        return _Cursor(self.fail_with)

    def close(self):
        """Record that the dead connection was dropped."""
        self.closed = True


def _client(monkeypatch, connections):
    """A client whose connector hands out the given connections in order."""
    handed_out = []

    def connect(**_kwargs):
        """Hand out the next prepared connection."""
        conn = connections[len(handed_out)]
        handed_out.append(conn)
        return conn

    connector = SimpleNamespace(Error=Exception, connect=connect)
    monkeypatch.setattr(snowflake_client, "snowflake_connector", connector)
    monkeypatch.setattr(snowflake_client, "SNOWFLAKE_AVAILABLE", True)
    client = SnowflakeClient({"account": "ACCT", "user": "U", "password": "P"})
    return client, handed_out


def test_expired_session_reconnects_and_retries_the_query(monkeypatch):
    """The first connection is dead; the retry on a fresh one succeeds."""
    dead, fresh = _Connection(_EXPIRED), _Connection()
    client, handed_out = _client(monkeypatch, [dead, fresh])

    cursor, error = client.execute("SELECT 1 /* reconnect-direct */", use_cache=False)

    assert error is None
    assert cursor is not None
    assert dead.closed
    assert handed_out == [dead, fresh]


def test_cached_read_path_also_reconnects(monkeypatch):
    """Metadata and SELECT reads go through the cached path and recover the same way."""
    dead, fresh = _Connection(_EXPIRED), _Connection()
    client, handed_out = _client(monkeypatch, [dead, fresh])

    cursor, error = client.execute("SELECT 2 /* reconnect-cached */")

    assert error is None
    assert cursor is not None
    assert handed_out == [dead, fresh]


def test_an_ordinary_query_error_does_not_reconnect(monkeypatch):
    """Only dead sessions trigger a reconnect; a bad statement is reported as before."""
    conn = _Connection("002003 (42S02): Object does not exist")
    client, handed_out = _client(monkeypatch, [conn])

    cursor, error = client.execute("SELECT 3 /* no-reconnect */", use_cache=False)

    assert cursor is None
    assert error is not None
    assert "does not exist" in error
    assert handed_out == [conn]
    assert not conn.closed


def test_reconnect_is_attempted_only_once(monkeypatch):
    """A session that is still dead after reconnecting is reported, not retried forever."""
    first, second = _Connection(_EXPIRED), _Connection(_EXPIRED)
    client, handed_out = _client(monkeypatch, [first, second])

    cursor, error = client.execute("SELECT 4 /* retry-once */", use_cache=False)

    assert cursor is None
    assert error is not None
    assert "390114" in error
    assert handed_out == [first, second]

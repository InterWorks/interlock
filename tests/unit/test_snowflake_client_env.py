"""The client picks up a named connection profile from SNOWFLAKE_CONNECTION."""

from src.infrastructure.databases.snowflake import snowflake_client
from src.infrastructure.databases.snowflake.snowflake_client import SnowflakeClient

_VARS = (
    "SNOWFLAKE_ACCOUNT", "SNOWFLAKE_USER", "SNOWFLAKE_PASSWORD", "SNOWFLAKE_WAREHOUSE",
    "SNOWFLAKE_DATABASE", "SNOWFLAKE_SCHEMA", "SNOWFLAKE_ROLE", "SNOWFLAKE_CONNECTION",
)


def _clear(monkeypatch):
    """Removes all Snowflake environment variables for the test."""
    for name in _VARS:
        monkeypatch.delenv(name, raising=False)


def test_named_profile_from_environment(monkeypatch):
    """Uses SNOWFLAKE_CONNECTION as the connection param and counts the client as configured."""
    _clear(monkeypatch)
    monkeypatch.setenv("SNOWFLAKE_CONNECTION", "developer-testing")

    client = SnowflakeClient()

    assert client.params["connection"] == "developer-testing"
    assert client.is_configured()


def test_no_environment_means_not_configured(monkeypatch):
    """Has no connection param and is not configured when no Snowflake variables are set."""
    _clear(monkeypatch)

    client = SnowflakeClient()

    assert "connection" not in client.params
    assert not client.is_configured()


def test_native_app_connects_with_the_session_token(monkeypatch, tmp_path):
    """Inside Snowflake the client authenticates with the service token, not a profile."""
    _clear(monkeypatch)
    token_file = tmp_path / "token"
    token_file.write_text("abc.def\n", encoding="utf-8")
    monkeypatch.setattr(snowflake_client, "NATIVE_APP_TOKEN_PATH", str(token_file))
    monkeypatch.setenv("SNOWFLAKE_HOST", "acct.snowflakecomputing.com")
    monkeypatch.setenv("SNOWFLAKE_ACCOUNT", "ACCT")
    monkeypatch.setenv("SNOWFLAKE_WAREHOUSE", "WH")
    captured = {}

    class _FakeConnector:
        Error = Exception

        @staticmethod
        def connect(**kwargs):
            captured.update(kwargs)
            return object()

    monkeypatch.setattr(snowflake_client, "snowflake_connector", _FakeConnector)
    monkeypatch.setattr(snowflake_client, "SNOWFLAKE_AVAILABLE", True)

    client = SnowflakeClient()

    assert client.connect()
    assert captured == {
        "host": "acct.snowflakecomputing.com",
        "account": "ACCT",
        "authenticator": "oauth",
        "token": "abc.def",
        "warehouse": "WH",
    }
    assert "connection_name" not in captured


def test_native_app_token_is_reread_on_each_connect(monkeypatch, tmp_path):
    """The token is refreshed by Snowflake, so a reconnect must pick up the new value."""
    _clear(monkeypatch)
    token_file = tmp_path / "token"
    monkeypatch.setattr(snowflake_client, "NATIVE_APP_TOKEN_PATH", str(token_file))

    token_file.write_text("first", encoding="utf-8")
    assert SnowflakeClient._native_app_connection_params()["token"] == "first"
    token_file.write_text("second", encoding="utf-8")
    assert SnowflakeClient._native_app_connection_params()["token"] == "second"

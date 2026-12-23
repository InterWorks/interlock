"""Snowflake client for connection management with native app support"""

from __future__ import annotations

import os
from typing import Any, TypeGuard, cast

try:
    from cachetools import TTLCache
    CACHETOOLS_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised in environments without the dependency
    TTLCache = None
    CACHETOOLS_AVAILABLE = False

# Exception tuples for the optional dependencies below are narrowed to what each
# dependency actually raises, and fall back to inert/network-only tuples when the
# dependency is absent.
try:
    from snowflake import connector as snowflake_connector
    from snowflake.connector import DictCursor
    SNOWFLAKE_AVAILABLE = True
    _DRIVER_ERRORS: tuple[type[BaseException], ...] = (snowflake_connector.Error, OSError)
except ImportError:  # pragma: no cover - exercised in environments without the dependency
    snowflake_connector = None
    DictCursor = None
    SNOWFLAKE_AVAILABLE = False
    _DRIVER_ERRORS = (OSError,)

from src.infrastructure.databases.base_client import BaseDatabaseClient
from src.infrastructure.databases.provider_auth import is_auth_expired, record_if_auth_expired

#: File Snowflake Container Services writes the service's OAuth token to.
NATIVE_APP_TOKEN_PATH = "/snowflake/session/token"

# Process-wide query cache: 1024 items, 5 minute TTL
if CACHETOOLS_AVAILABLE and TTLCache is not None:
    _BACKEND_CACHE = TTLCache(maxsize=1024, ttl=300)
else:
    _BACKEND_CACHE = {}

class CachedCursor:
    """Mock cursor that behaves like a Snowflake cursor but uses cached data."""
    def __init__(self, rows: list[dict[str, Any]]):
        """Initialize the component."""
        self._rows = rows
        self._idx = 0
        self.rowcount = len(rows)

    def fetchall(self) -> list[dict[str, Any]]:
        """Execute the fetchall operation."""
        return self._rows

    def fetchone(self) -> dict[str, Any] | None:
        """Execute the fetchone operation."""
        if self._idx < len(self._rows):
            row = self._rows[self._idx]
            self._idx += 1
            return row
        return None

    def __iter__(self):
        """Implement the __iter__ protocol hook."""
        return iter(self._rows)


def _is_cached_rows(value: object) -> TypeGuard[list[dict[str, Any]]]:
    """Return whether a cached value has the cursor row shape."""
    return isinstance(value, list) and all(isinstance(row, dict) for row in value)


class SnowflakeClient(BaseDatabaseClient):
    """Manages Snowflake connections and execution."""

    def __init__(self, connection_params: dict[str, Any] | None = None):
        """Initialize the component."""
        super().__init__(provider="snowflake", connection_params=connection_params)
        self._is_native_app = False

        # Check if running in Snowflake Native App environment
        if os.path.exists(NATIVE_APP_TOKEN_PATH):
            self._is_native_app = True

        # Load environment variables if params are empty
        if not self.params:
            env_params = {
                "account": os.getenv("SNOWFLAKE_ACCOUNT"),
                "user": os.getenv("SNOWFLAKE_USER"),
                "password": os.getenv("SNOWFLAKE_PASSWORD"),
                "warehouse": os.getenv("SNOWFLAKE_WAREHOUSE"),
                "database": os.getenv("SNOWFLAKE_DATABASE"),
                "schema": os.getenv("SNOWFLAKE_SCHEMA"),
                "role": os.getenv("SNOWFLAKE_ROLE"),
                # Named profile in ~/.snowflake/connections.toml (same variable the deploy
                # script uses); explicit values above still override the profile.
                "connection": os.getenv("SNOWFLAKE_CONNECTION"),
            }
            # Clean up None values
            self.params.update({k: v for k, v in env_params.items() if v is not None})

    @staticmethod
    def _native_app_connection_params() -> dict[str, Any]:
        """Return the connection parameters for a container running inside Snowflake.

        Snowflake Container Services injects ``SNOWFLAKE_HOST`` and ``SNOWFLAKE_ACCOUNT``
        and writes a short-lived OAuth token to ``/snowflake/session/token``. The token is
        read on every call because Snowflake refreshes it; a stale copy stops working.
        """
        with open(NATIVE_APP_TOKEN_PATH, encoding="utf-8") as token_file:
            token = token_file.read().strip()
        params: dict[str, Any] = {
            "host": os.getenv("SNOWFLAKE_HOST"),
            "account": os.getenv("SNOWFLAKE_ACCOUNT"),
            "authenticator": "oauth",
            "token": token,
        }
        warehouse = os.getenv("SNOWFLAKE_WAREHOUSE")
        if warehouse:
            params["warehouse"] = warehouse
        return params

    def connect(self) -> bool:
        """Establish a connection to Snowflake."""
        if not SNOWFLAKE_AVAILABLE or snowflake_connector is None:
            self._error = "snowflake-connector-python is not installed"
            return False

        try:
            connector = snowflake_connector
            if self._is_native_app:
                self._conn = connector.connect(**self._native_app_connection_params())
            elif "connection" in self.params:
                conn_name_val = self.params.pop("connection")
                try:
                    if isinstance(conn_name_val, str):
                        self._conn = connector.connect(
                            connection_name=conn_name_val, **self.params)
                    else:
                        self._conn = connector.connect(**self.params)
                finally:
                    self.params["connection"] = conn_name_val
            else:
                self._conn = connector.connect(**self.params)

            self._error = None
            return True
        except (*_DRIVER_ERRORS, TypeError) as e:
            # Driver/network failures and bad connection params are reported to the
            # caller as a message; anything else is a bug and should surface.
            self._error = str(e)
            return False

    def _failure(self, error: str | None) -> str | None:
        """Pass an error message through, noting it if the session itself has died.

        Callers keep degrading to an empty result; the API layer uses what was
        noted here to answer 401 rather than a misleading empty 200.
        """
        record_if_auth_expired(error)
        return error

    def _recover_session(self, error: str) -> bool:
        """Reconnect after the session behind this connection has expired.

        A connection that Snowflake has expired never works again, but ``connect`` only runs
        when there is no connection, so without this every later query would fail until the
        process restarted. Reconnecting re-reads the service's refreshed OAuth token.
        Returns True when a fresh connection is ready, so the caller can retry once.
        """
        if not is_auth_expired(error):
            return False
        try:
            self.close()
        except _DRIVER_ERRORS:
            self._conn = None  # the dead connection cannot be closed cleanly; drop it anyway
        return self.connect()

    def execute(
            self,
            sql: str,
            params: Any | None = None,
            use_cache: bool = True,
            _retried: bool = False) -> tuple[Any | None, str | None]:
        """
        Execute a SQL query and return (cursor, error_message).

        Args:
            sql: SQL statement to execute
            params: Optional parameters for the query
            use_cache: If True, metadata (SHOW/DESCRIBE) queries will be cached to reduce costs.
        """
        if not self._conn and not self.connect():
            return None, self._failure(self._error)

        if self._conn is None:
            return None, self._failure(self._error or "Connection is not initialized.")

        try:
            # OPTIMIZATION: Invalidate cache on mutations (writes)
            upper_sql = sql.upper()
            is_mutation = any(
                keyword in upper_sql for keyword in [
                    "INSERT ", "UPDATE ", "DELETE ", "MERGE ",
                    "CREATE ", "DROP ", "GRANT ", "REVOKE "])
            if is_mutation:
                _BACKEND_CACHE.clear()

            # OPTIMIZATION: Use cached execution for metadata and
            # explicitly requested read-only queries.
            # This significantly reduces Snowflake costs by preventing
            # redundant repeated queries.

            # 1. Automatic caching for SHOW, DESCRIBE, CURRENT_ functions
            is_metadata_query = any(keyword in upper_sql for keyword in [
                "SHOW ", "DESCRIBE ", "CURRENT_", "LIST "])

            # 2. Heuristic for control table SELECTs or ACCOUNT_USAGE queries that are costly
            is_costly_select = "ACCOUNT_USAGE" in upper_sql or "INFORMATION_SCHEMA" in upper_sql

            # 3. Explicitly requested cache for SELECT queries
            is_select = sql.strip().upper().startswith("SELECT")

            # Bound parameters are part of a query's identity, so they must form part
            # of the cache key. Only hashable positional params can be cached safely;
            # anything else (e.g. a dict) bypasses the cache rather than risk a
            # collision serving one query's rows for another's inputs.
            cache_params = self._cacheable_params(params)

            if use_cache and (
                is_metadata_query or is_costly_select or is_select) and cache_params is not None:
                # Try the process-wide cache first
                cache_key = (
                    f"{self.params.get('account')}:{self.params.get('user')}:"
                    f"{sql}:{cache_params!r}"
                )
                if cache_key in _BACKEND_CACHE:
                    cached_data = _BACKEND_CACHE[cache_key]
                    if _is_cached_rows(cached_data):
                        return CachedCursor(cached_data), None

                results, err = self._fetch_direct(sql, cache_params)
                if err:
                    return None, self._failure(err)

                # Store in backend cache for next time
                _BACKEND_CACHE[cache_key] = results or []
                return CachedCursor(results or []), None

            # Standard non-cached execution
            # We use DictCursor by default as repositories expect dict-like rows
            cursor_class = cast(Any, DictCursor)
            cursor = self._conn.cursor(cursor_class)
            if params:
                cursor.execute(sql, params)
            else:
                cursor.execute(sql)
            return cursor, None
        except _DRIVER_ERRORS as e:
            if not _retried and self._recover_session(str(e)):
                return self.execute(sql, params, use_cache, _retried=True)
            return None, self._failure(str(e))

    @staticmethod
    def _cacheable_params(params: Any | None) -> tuple[Any, ...] | None:
        """Normalise bound params to a hashable tuple, or None if not cacheable."""
        if params is None:
            return ()
        if isinstance(params, (list, tuple)):
            try:
                normalised = tuple(params)
                hash(normalised)
                return normalised
            except TypeError:
                return None
        return None

    def _fetch_direct(
            self,
            sql: str,
            params: tuple[Any, ...] | None = None,
            _retried: bool = False) -> tuple[
                list[dict[str, Any]] | None, str | None]:
        """Direct database fetch without caching"""
        if not self._conn and not self.connect():
            return None, self._failure(self._error)

        if self._conn is None:
            return None, self._failure(self._error or "Connection is not initialized.")

        try:
            cursor_class = cast(Any, DictCursor)
            cursor = self._conn.cursor(cursor_class)
            if params:
                cursor.execute(sql, params)
            else:
                cursor.execute(sql)
            results = cursor.fetchall()
            # Ensure results is a list of dicts for typing compatibility
            typed_results: list[dict[str, Any]] = []
            if results:
                for row in results:
                    if isinstance(row, dict):
                        typed_results.append(row)
            return typed_results, None
        except _DRIVER_ERRORS as e:
            if not _retried and self._recover_session(str(e)):
                return self._fetch_direct(sql, params, _retried=True)
            return None, self._failure(str(e))

    @property
    def is_native_app(self) -> bool:
        """True when running inside a Snowflake Native App container."""
        return self._is_native_app

    def is_configured(self) -> bool:
        """Check if required credentials are provided."""
        if self._is_native_app:
            return True

        # If a named connection is provided, assume it's configured externally
        if "connection" in self.params and self.params["connection"]:
            return True

        required = ["account", "user"]
        if "password" not in self.params and "private_key" not in self.params:
            return False

        return all(k in self.params for k in required)

    def get_missing_credentials(self) -> list[str]:
        """Return get missing credentials."""
        if self._is_native_app:
            return []

        missing = []
        for k in ["account", "user"]:
            if k not in self.params:
                missing.append(k)

        if "password" not in self.params and "private_key" not in self.params:
            missing.append("password/private_key")

        return missing

    def test_connection(self) -> tuple[bool, str]:
        """Test the connection and return (success, message)."""
        if self.connect():
            return True, "Successfully connected to Snowflake"
        return False, self._error or "Unknown connection error"

    def get_error(self) -> str | None:
        """Return get error."""
        return self._error

    @property
    def account(self) -> str | None:
        """Execute the account operation."""
        return self.params.get("account")

    @account.setter
    def account(self, value: str | None):
        """Execute the account operation."""
        self.params["account"] = value

    @property
    def user(self) -> str | None:
        """Execute the user operation."""
        return self.params.get("user")

    @user.setter
    def user(self, value: str | None):
        """Execute the user operation."""
        self.params["user"] = value

    def close(self):
        """Close connection."""
        if self._conn:
            self._conn.close()
            self._conn = None

    # Helper methods for setup_service.py
    def get_environment_info(self) -> dict[str, Any]:
        """Get environment information."""
        cursor, error = self.execute(
            "SELECT CURRENT_VERSION(), CURRENT_REGION(), CURRENT_ACCOUNT()")
        if error or not cursor:
            return {}
        row = cursor.fetchone()
        if not row:
            return {}
        return {
            "version": row.get("CURRENT_VERSION()"),
            "region": row.get("CURRENT_REGION()"),
            "account": row.get("CURRENT_ACCOUNT()"),
        }

    def get_warehouses(self) -> list[str]:
        """Get list of warehouses."""
        cursor, error = self.execute("SHOW WAREHOUSES")
        if error or not cursor:
            return []
        return [row.get("name") for row in cursor.fetchall()]

    def get_databases(self) -> list[str]:
        """Get list of databases."""
        cursor, error = self.execute("SHOW DATABASES")
        if error or not cursor:
            return []
        return [row.get("name") for row in cursor.fetchall()]

def get_snowflake_connection() -> SnowflakeClient:
    """Factory function for container.py"""
    return SnowflakeClient()

"""Databricks RBAC gateway.

Databricks/Unity Catalog governs access with catalog and schema grants to
groups, not with Snowflake-style account and database roles. That mapping has
not been designed, so mutating operations raise rather than reporting success
they did not achieve.

Reads return empty collections so status and diagnostic screens degrade to
"nothing found" instead of crashing.
"""

from __future__ import annotations

from typing import Any

from src.domain.rbac.contracts import DatabaseRoleGateway, RBACExecutionGateway

UNSUPPORTED = (
    "Databricks RBAC is not implemented. Unity Catalog uses catalog/schema "
    "grants to groups rather than Snowflake-style roles, and that mapping has "
    "not been designed yet."
)


class DatabricksRBACExecutionGateway(RBACExecutionGateway, DatabaseRoleGateway):
    """Databricks RBAC gateway: reads degrade, writes refuse."""

    provider = "databricks"

    def __init__(self, session: Any | None = None, role_repo: Any | None = None) -> None:
        """Initialize the component."""
        self.session = session
        self.role_repo = role_repo

    # -- mutations: refuse rather than claim success --------------------

    def create_account_role(self, role_name: str, comment: str = "") -> bool:
        """Create or render create account role."""
        raise NotImplementedError(UNSUPPORTED)

    def create_database_role(self, database_name: str, role_name: str, comment: str = "") -> bool:
        """Create or render create database role."""
        raise NotImplementedError(UNSUPPORTED)

    def grant_role_to_user(self, role_name: str, user_name: str) -> bool:
        """Apply the grant role to user operation."""
        raise NotImplementedError(UNSUPPORTED)

    def grant_role_to_role(self, parent_role: str, child_role: str) -> bool:
        """Apply the grant role to role operation."""
        raise NotImplementedError(UNSUPPORTED)

    def revoke_role_from_user(self, role_name: str, user_name: str) -> bool:
        """Apply the revoke role from user operation."""
        raise NotImplementedError(UNSUPPORTED)

    def revoke_role_from_role(self, parent_role: str, child_role: str) -> bool:
        """Apply the revoke role from role operation."""
        raise NotImplementedError(UNSUPPORTED)

    def delete_role(self, role_name: str) -> bool:
        """Apply the delete role operation."""
        raise NotImplementedError(UNSUPPORTED)

    # -- reads: degrade to empty ---------------------------------------

    def get_provider_roles(self) -> list[str]:
        """Return get provider roles."""
        return []

    def get_actual_role_hierarchy(self) -> dict[str, list[str]]:
        """Return get actual role hierarchy."""
        return {}

    def list_databases(self) -> list[str]:
        """Return list databases."""
        return []

    def list_schemas(self, database_name: str) -> list[str]:
        """Return list schemas."""
        return []

    def list_tables(self, database_name: str, schema_name: str) -> list[str]:
        """Return list tables."""
        return []

    def list_columns(self, database_name: str, schema_name: str, table_name: str) -> list[str]:
        """Return list columns."""
        return []

    def database_exists(self, database_name: str) -> bool:
        """Execute the database exists operation."""
        return False

    def list_database_roles(self, database_name: str) -> list[str]:
        """Return list database roles."""
        return []

    def get_grants_to_database_role(
            self, database_name: str, role_name: str) -> list[dict[str, Any]]:
        """Return get grants to database role."""
        return []

    def get_grants_on_database_role(
            self, database_name: str, role_name: str) -> list[dict[str, Any]]:
        """Return get grants on database role."""
        return []

    def get_role_object_grants(self, role_name: str) -> list[dict[str, Any]]:
        """Return get role object grants."""
        return []

    def get_role_users(self, role_name: str) -> list[str]:
        """Return the users a role is granted to (not available for this provider yet)."""
        return []

    # -- statement construction: refuse --------------------------------

    def sql_create_database_role(self, database_name: str, role_name: str) -> str:
        """Execute the sql create database role operation."""
        raise NotImplementedError(UNSUPPORTED)

    def sql_grant_database_role_to_role(
            self, database_name: str, child_role: str, parent_role: str) -> str:
        """Execute the sql grant database role to role operation."""
        raise NotImplementedError(UNSUPPORTED)

    def sql_grant_database_role_to_account_role(
            self, database_name: str, role_name: str, account_role_name: str) -> str:
        """Execute the sql grant database role to account role operation."""
        raise NotImplementedError(UNSUPPORTED)

    def sql_grant_privilege_on_database(
            self, privilege: str, database_name: str, role_name: str) -> str:
        """Execute the sql grant privilege on database operation."""
        raise NotImplementedError(UNSUPPORTED)

    def sql_grant_privilege_on_all_schemas(
        self, privilege: str, database_name: str,
        role_name: str, revoke_current_grants: bool = False
    ) -> str:
        """Execute the sql grant privilege on all schemas operation."""
        raise NotImplementedError(UNSUPPORTED)

    def sql_grant_privilege_on_all_objects(
        self, privilege: str, object_type: str, database_name: str, role_name: str,
        revoke_current_grants: bool = False
    ) -> str:
        """Execute the sql grant privilege on all objects operation."""
        raise NotImplementedError(UNSUPPORTED)

    def sql_grant_privilege_on_future_schemas(
            self, privilege: str, database_name: str, role_name: str) -> str:
        """Execute the sql grant privilege on future schemas operation."""
        raise NotImplementedError(UNSUPPORTED)

    def sql_grant_privilege_on_future_objects(
            self, privilege: str, object_type: str, database_name: str, role_name: str) -> str:
        """Execute the sql grant privilege on future objects operation."""
        raise NotImplementedError(UNSUPPORTED)

    def get_future_grants_to_database_role(
            self, database_name: str, role_name: str) -> list[dict[str, Any]]:
        """Unity Catalog has no future-grant equivalent."""
        return []

    def sql_grant_privilege_to_role(
        self, privilege: str, object_type: str, object_name: str | None, role_name: str
    ) -> str:
        """Execute the sql grant privilege to role operation."""
        raise NotImplementedError(UNSUPPORTED)

    def sql_revoke_privilege_from_role(
        self, privilege: str, object_type: str, object_name: str | None, role_name: str
    ) -> str:
        """Execute the sql revoke privilege from role operation."""
        raise NotImplementedError(UNSUPPORTED)

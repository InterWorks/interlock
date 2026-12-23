"""RBAC Snowflake Execution Gateway

Executes RBAC metadata (from control tables) as actual Snowflake role deployments.
Handles role creation, grants, revocation, and circular dependency detection.
"""

import logging
import re
from typing import Any, cast

from src.domain.core.exceptions import AppError, DatabaseUnavailableError
from src.domain.rbac.contracts import (
    DatabaseRoleGateway,
    RBACExecutionGateway,
    RoleRepository,
)
from src.infrastructure.databases.errors import DRIVER_ERRORS
from src.infrastructure.databases.snowflake.snowflake_client import SnowflakeClient
from src.infrastructure.sql_identifiers import validate_identifier

logger = logging.getLogger(__name__)


class SnowflakeRBACExecutionGateway(RBACExecutionGateway, DatabaseRoleGateway):
    """Execute RBAC operations against Snowflake"""

    provider: str = "snowflake"
    SYSTEM_ROLES = {'ACCOUNTADMIN', 'SECURITYADMIN', 'USERADMIN', 'SYSADMIN', 'PUBLIC', 'ORGADMIN'}
    PROTECTED_ROLES = SYSTEM_ROLES

    def __init__(self, session: SnowflakeClient, role_repo: RoleRepository):
        """Initialize with Snowflake session and role repository for validation"""
        self.provider = "snowflake"
        self.session = session
        self.role_repo = role_repo

    def _get_session(self) -> SnowflakeClient:
        """Get session, asserting it is not None.

        Raises the typed unavailability error rather than ``RuntimeError`` so
        the read methods below can catch it by type and still honour the
        "reads degrade rather than raise" contract.
        """
        if self.session is None:
            raise DatabaseUnavailableError(
                "No Snowflake session is available.",
                operation="reach Snowflake",
            )
        return cast(SnowflakeClient, self.session)

    # =========================================================================
    # ROLE CREATION
    # =========================================================================

    def create_account_role(self, role_name: str, comment: str = "") -> bool:
        """Create account-level role in Snowflake"""
        try:
            if self._is_protected_role(role_name):
                raise ValueError(f"Cannot create protected role: {role_name}")

            comment_clause = f" COMMENT = '{comment}'" if comment else ""
            sql = f"CREATE ROLE IF NOT EXISTS {role_name}{comment_clause}"

            self._get_session().execute(sql)
            return True

        except (*DRIVER_ERRORS, AppError) as e:
            print(f"❌ Failed to create role {role_name}: {str(e)}")
            return False

    def create_database_role(self, database_name: str, role_name: str,
                           comment: str = "") -> bool:
        """Create database-scoped role in Snowflake"""
        try:
            comment_clause = f" COMMENT = '{comment}'" if comment else ""
            sql = f"CREATE DATABASE ROLE IF NOT EXISTS {database_name}.{role_name}{comment_clause}"

            self._get_session().execute(sql)
            return True

        except (*DRIVER_ERRORS, AppError) as e:
            print(f"❌ Failed to create database role {database_name}.{role_name}: {str(e)}")
            return False

    # =========================================================================
    # ROLE GRANTS & HIERARCHY
    # =========================================================================

    def grant_role_to_user(self, role_name: str, user_name: str) -> bool:
        """Grant role to user in Snowflake"""
        try:
            sql = f"GRANT ROLE {role_name} TO USER {user_name}"
            self._get_session().execute(sql)
            return True

        except (*DRIVER_ERRORS, AppError) as e:
            print(f"❌ Failed to grant {role_name} to user {user_name}: {str(e)}")
            return False

    def grant_role_to_role(self, parent_role: str, child_role: str) -> bool:
        """Grant role to role (build hierarchy) in Snowflake"""
        try:
            # Check for circular dependency BEFORE executing
            if self._would_create_cycle(parent_role, child_role):
                # Don't error out, just log and skip to allow the rest of the template
                print(
                    f"⚠️ Circular dependency detected, "
                    f"skipping grant: {child_role} → {parent_role}")
                return True

            sql = f"GRANT ROLE {child_role} TO ROLE {parent_role}"
            self._get_session().execute(sql)
            return True

        except (*DRIVER_ERRORS, AppError) as e:
            print(f"❌ Failed to grant {child_role} to role {parent_role}: {str(e)}")
            return False

    # =========================================================================
    # ROLE REVOCATION
    # =========================================================================

    def revoke_role_from_user(self, role_name: str, user_name: str) -> bool:
        """Revoke role from user"""
        try:
            sql = f"REVOKE ROLE {role_name} FROM USER {user_name}"
            self._get_session().execute(sql)
            return True

        except (*DRIVER_ERRORS, AppError) as e:
            print(f"❌ Failed to revoke {role_name} from user {user_name}: {str(e)}")
            return False

    def revoke_role_from_role(self, parent_role: str, child_role: str) -> bool:
        """Revoke role from role (break hierarchy)"""
        try:
            sql = f"REVOKE ROLE {child_role} FROM ROLE {parent_role}"
            self._get_session().execute(sql)
            return True

        except (*DRIVER_ERRORS, AppError) as e:
            print(f"❌ Failed to revoke {child_role} from role {parent_role}: {str(e)}")
            return False

    # =========================================================================
    # ROLE DELETION
    # =========================================================================

    def delete_role(self, role_name: str) -> bool:
        """Delete role from Snowflake"""
        try:
            if self._is_protected_role(role_name):
                raise ValueError(f"Cannot delete protected role: {role_name}")

            sql = f"DROP ROLE IF EXISTS {role_name}"
            self._get_session().execute(sql)
            return True

        except (*DRIVER_ERRORS, AppError) as e:
            print(f"❌ Failed to delete role {role_name}: {str(e)}")
            return False

    # =========================================================================
    # CIRCULAR DEPENDENCY DETECTION
    # =========================================================================

    def _would_create_cycle(self, parent_role: str, child_role: str) -> bool:
        """Check if granting child_role to parent_role would create a cycle"""
        # Get all roles from the repository
        all_roles = self.role_repo.find_all()
        # Build adjacency list: role -> list of parent roles
        # In this repo, parent_role_name is stored on the child role record
        graph: dict[str, str] = {
            r.role_name.upper(): r.parent_role_name.upper()
            for r in all_roles if r.parent_role_name}

        # Snowflake grants: GRANT ROLE <child> TO ROLE <parent>
        # This means parent inherits from child.
        # A cycle exists if parent is already a descendant of child.

        # Traverse upward from parent_role to see if child_role is already a parent/ancestor
        visited: set[str] = set()
        current = parent_role.upper()

        while current:
            if current == child_role.upper():
                # If parent already has child as an ancestor,
                # then granting child to parent would create a cycle
                return True

            if current in visited:
                break

            visited.add(current)
            current = graph.get(current)

        return False

    def detect_circular_dependency(self, parent_role: str, child_role: str) -> str | None:
        """Detect and return description of circular dependency if present"""
        if self._would_create_cycle(parent_role, child_role):
            return f"Circular dependency: {parent_role} → {child_role} → ... → {parent_role}"
        return None

    # =========================================================================
    # PROTECTION & VALIDATION
    # =========================================================================

    def _is_protected_role(self, role_name: str) -> bool:
        """Check if role is system-protected"""
        return role_name.upper() in self.PROTECTED_ROLES

    def validate_role_hierarchy(self, parent_role: str, child_role: str) -> list[str]:
        """Validate role hierarchy before granting"""
        errors = []

        # Check for protected roles
        if self._is_protected_role(parent_role):
            errors.append(f"Cannot grant to protected role: {parent_role}")
        if self._is_protected_role(child_role):
            errors.append(f"Cannot use protected role as child: {child_role}")

        # Check for circular dependency
        if self._would_create_cycle(parent_role, child_role):
            errors.append(f"Circular dependency: {parent_role} → {child_role} creates cycle")

        # Check that parent role exists
        parent = self.role_repo.find_by_name(parent_role)
        if not parent:
            errors.append(f"Parent role not found: {parent_role}")

        # Check that child role exists
        child = self.role_repo.find_by_name(child_role)
        if not child:
            errors.append(f"Child role not found: {child_role}")

        return errors

    # =========================================================================
    # SNOWFLAKE EXECUTION HELPER
    # =========================================================================

    def list_databases(self) -> list[str]:
        """Query Snowflake for databases that can hold database roles.

        Shared databases are excluded because they do not support DATABASE ROLE
        creation.
        """
        try:
            cursor, error = self._get_session().execute("SHOW DATABASES")

            if error:
                print(f"❌ Failed to fetch databases: {error}")
                return []

            databases = []
            if cursor:
                for row in cursor.fetchall():
                    name = row.get('name') or row.get('NAME')
                    kind = row.get('kind') or row.get('KIND')
                    # Connector result shapes vary by Snowflake version and
                    # privileges. A missing KIND must not hide standard
                    # databases; only known shared/imported databases are
                    # excluded because they cannot host database roles.
                    kind_text = str(kind or '').upper()
                    if name and 'IMPORTED' not in kind_text and 'SHARE' not in kind_text:
                        databases.append(str(name))
            return databases
        except (*DRIVER_ERRORS, AppError) as e:
            print(f"❌ Failed to fetch databases from Snowflake: {str(e)}")
            return []

    def list_schemas(self, database_name: str) -> list[str]:
        """Query Snowflake for schemas within a database."""
        rows = self._fetch_rows(f"SHOW SCHEMAS IN DATABASE {self._identifier(database_name)}")
        return [str(name) for row in rows if (name := row.get('name') or row.get('NAME'))]

    def list_tables(self, database_name: str, schema_name: str) -> list[str]:
        """Query Snowflake for tables within a database schema."""
        schema = f"{self._identifier(database_name)}.{self._identifier(schema_name)}"
        rows = self._fetch_rows(f"SHOW TABLES IN SCHEMA {schema}")
        return [str(name) for row in rows if (name := row.get('name') or row.get('NAME'))]

    def list_columns(self, database_name: str, schema_name: str, table_name: str) -> list[str]:
        """Query Snowflake for columns within a table."""
        table = (
            f"{self._identifier(database_name)}."
            f"{self._identifier(schema_name)}.{self._identifier(table_name)}"
        )
        rows = self._fetch_rows(f"SHOW COLUMNS IN TABLE {table}")
        return [
            str(name) for row in rows
            if (name := row.get('column_name') or row.get('COLUMN_NAME'))
        ]

    def get_provider_roles(self) -> list[str]:
        """Query Snowflake for actual roles (used for drift detection)"""
        try:
            sql = "SHOW ROLES"
            cursor, error = self._get_session().execute(sql)

            if error:
                print(f"❌ Failed to fetch roles: {error}")
                return []

            roles = []
            if cursor:
                rows = cursor.fetchall()
                for row in rows:
                    # row is a Row object (dict-like)
                    role_name = row.get('name') or row.get('NAME')
                    if role_name:
                        roles.append(str(role_name))
            return roles
        except (*DRIVER_ERRORS, AppError) as e:
            print(f"❌ Failed to fetch roles from Snowflake: {str(e)}")
            return []

    def get_actual_role_hierarchy(self) -> dict[str, list[str]]:
        """Query Snowflake for actual role grants (parent → [children])"""
        try:
            # Query the Information Schema for real-time grants
            # This avoids the 2-hour latency of ACCOUNT_USAGE
            # and works better for small-to-medium accounts.
            sql = """
            SELECT
                parent_role.name as PARENT_ROLE,
                child_role.name as CHILD_ROLE
            FROM (
                SELECT name, 'ROLE' as type FROM SNOWFLAKE.INFORMATION_SCHEMA.APPLICABLE_ROLES
                UNION
                SELECT name, 'ROLE' as type FROM SNOWFLAKE.INFORMATION_SCHEMA.ENABLED_ROLES
            ) as roles
            CROSS JOIN LATERAL (
                SELECT grantee_name as parent, name as child
                FROM SNOWFLAKE.ACCOUNT_USAGE.GRANTS_TO_ROLES
                WHERE GRANTED_TO = 'ROLE'
                AND GRANTED_ON = 'ROLE'
                AND DELETED_ON IS NULL
            ) as grants
            LIMIT 0 -- Dummy to show intent. We should actually just use recursive
            -- SHOW GRANTS or ACCOUNT_USAGE with a hint
            """

            # REVISION: Since ACCOUNT_USAGE has latency, we will use a hybrid approach
            # for the "Live" view to ensure newly created roles show up correctly.

            # 1. Get the base hierarchy from ACCOUNT_USAGE (the 'big' map)
            sql = """
            SELECT
                GRANTEE_NAME as PARENT_ROLE,
                NAME as CHILD_ROLE
            FROM SNOWFLAKE.ACCOUNT_USAGE.GRANTS_TO_ROLES
            WHERE GRANTED_TO = 'ROLE'
              AND GRANTED_ON = 'ROLE'
              AND DELETED_ON IS NULL
            """
            cursor, error = self._get_session().execute(sql)
            if error:
                # ACCOUNT_USAGE is often ungranted; the SHOW GRANTS fallback
                # sees less but at least returns something real.
                logger.warning('ACCOUNT_USAGE hierarchy query failed: %s', error)
                return self._get_hierarchy_fallback()

            hierarchy = {}
            if cursor:
                rows = cursor.fetchall()
                for row in rows:
                    parent = (row.get('PARENT_ROLE') or row.get('parent_role', '')).upper()
                    child = (row.get('CHILD_ROLE') or row.get('child_role', '')).upper()
                    if parent and child:
                        if parent not in hierarchy:
                            hierarchy[parent] = []
                        if child not in hierarchy[parent]:
                            hierarchy[parent].append(child)

            # 2. SUPPLEMENT: Information Schema only shows roles granted to the CURRENT user.
            # We will use this to "patch" the hierarchy for newly created roles that haven't
            # hit ACCOUNT_USAGE yet.
            # Not implemented: INFORMATION_SCHEMA.ENABLED_ROLES only shows roles
            # granted to the *current* user, and the reliable real-time source
            # ('SHOW GRANTS ON ROLE <x>') would need one query per role. Callers
            # needing newly created roles should use _get_hierarchy_fallback.

            return hierarchy
        except (*DRIVER_ERRORS, AppError) as e:
            print(f"❌ Failed to fetch role hierarchy: {str(e)}")
            return self._get_hierarchy_fallback()

    def _get_hierarchy_fallback(self) -> dict[str, list[str]]:
        """Fallback method using SHOW GRANTS (limited to current role visibility)"""
        try:
            # SHOW GRANTS without parameters shows grants to current user/role
            sql = "SHOW GRANTS"
            cursor, error = self._get_session().execute(sql)
            if error:
                # Last resort already; nothing left to fall back to.
                logger.warning('SHOW GRANTS hierarchy fallback failed: %s', error)
                return {}

            hierarchy = {}
            if cursor:
                rows = cursor.fetchall()
                for row in rows:
                    # Use row.get with fallback for different Snowflake casing
                    granted_on = row.get('granted_on') or row.get('GRANTED_ON')
                    granted_to = row.get('granted_to') or row.get('GRANTED_TO')
                    name = row.get('name') or row.get('NAME')
                    grantee = row.get('grantee_name') or row.get('GRANTEE_NAME')

                    if granted_on == 'ROLE' and granted_to == 'ROLE':
                        parent = str(grantee).upper()
                        child = str(name).upper()
                        if parent not in hierarchy:
                            hierarchy[parent] = []
                        if child not in hierarchy[parent]:
                            hierarchy[parent].append(child)
            return hierarchy
        except (*DRIVER_ERRORS, AppError):
            return {}

    # =========================================================================
    # DATABASE-ROLE CAPABILITIES (DatabaseRoleGateway)
    # =========================================================================

    def _fetch_rows(
        self,
        sql: str,
        params: Any = None,
        *,
        log_failures: bool = True,
    ) -> list[dict[str, Any]]:
        """Run a read and return dict rows, [] on any failure."""
        try:
            cursor, error = self._get_session().execute(sql, params)
            if error or not cursor:
                if error:
                    log_method = logger.warning if log_failures else logger.debug
                    log_method('Query failed: %s', error)
                return []
            return [dict(row) for row in cursor.fetchall()]
        except (*DRIVER_ERRORS, AppError) as e:
            log_method = logger.warning if log_failures else logger.debug
            log_method('Query raised: %s', str(e))
            return []

    @staticmethod
    def _identifier(name: str) -> str:
        """Validate an object name used as an identifier in generated SQL."""
        return validate_identifier(name, "object name")

    def database_exists(self, database_name: str) -> bool:
        """Execute the database exists operation."""
        rows = self._fetch_rows("SHOW DATABASES LIKE %s", (database_name,))
        return bool(rows)

    def list_database_roles(self, database_name: str) -> list[str]:
        """Return list database roles."""
        rows = self._fetch_rows(f"SHOW DATABASE ROLES IN {self._identifier(database_name)}")
        names = []
        for row in rows:
            name = row.get('name') or row.get('NAME')
            if name:
                names.append(str(name))
        return names

    def get_grants_to_database_role(
            self, database_name: str, role_name: str) -> list[dict[str, Any]]:
        """Return get grants to database role."""
        db = self._identifier(database_name)
        return self._fetch_rows(
            f"SHOW GRANTS TO DATABASE ROLE {db}.{self._identifier(role_name)}",
            log_failures=False,
        )

    def get_grants_on_database_role(
            self, database_name: str, role_name: str) -> list[dict[str, Any]]:
        """Return get grants on database role."""
        db = self._identifier(database_name)
        return self._fetch_rows(
            f"SHOW GRANTS ON DATABASE ROLE {db}.{self._identifier(role_name)}",
            log_failures=False,
        )

    def get_role_object_grants(self, role_name: str) -> list[dict[str, Any]]:
        """Object grants for an account role, from the account usage catalog."""
        sql = """
        SELECT PRIVILEGE, GRANTED_ON, NAME, GRANT_OPTION AS WITH_GRANT_OPTION
        FROM SNOWFLAKE.ACCOUNT_USAGE.GRANTS_TO_ROLES
        WHERE GRANTEE_NAME = %s AND DELETED_ON IS NULL
        ORDER BY GRANTED_ON, NAME, PRIVILEGE
        """
        return self._fetch_rows(sql, (role_name,))

    def get_role_users(self, role_name: str) -> list[str]:
        """Users this account role is granted to, from the account usage catalog."""
        sql = """
        SELECT GRANTEE_NAME
        FROM SNOWFLAKE.ACCOUNT_USAGE.GRANTS_TO_USERS
        WHERE ROLE = %s AND DELETED_ON IS NULL
        ORDER BY GRANTEE_NAME
        """
        rows = self._fetch_rows(sql, (role_name,))
        return [str(row.get("GRANTEE_NAME") or row.get("grantee_name")) for row in rows]

    # -- statement construction ---------------------------------------

    def sql_create_database_role(self, database_name: str, role_name: str) -> str:
        """Execute the sql create database role operation."""
        db = self._identifier(database_name)
        return f"CREATE DATABASE ROLE IF NOT EXISTS {db}.{self._identifier(role_name)};"

    def sql_grant_database_role_to_role(
            self, database_name: str, child_role: str, parent_role: str) -> str:
        """Execute the sql grant database role to role operation."""
        db = self._identifier(database_name)
        child = f"{db}.{self._identifier(child_role)}"
        parent = f"{db}.{self._identifier(parent_role)}"
        return f"GRANT DATABASE ROLE {child} TO DATABASE ROLE {parent};"

    def sql_grant_database_role_to_account_role(
            self, database_name: str, role_name: str, account_role_name: str) -> str:
        """Statement granting a database role to an account role.

        Database roles cannot be granted directly to a user; the account role
        is the bridge between the two.
        """
        db = self._identifier(database_name)
        role = f"{db}.{self._identifier(role_name)}"
        account_role = self._identifier(account_role_name)
        return f"GRANT DATABASE ROLE {role} TO ROLE {account_role};"

    def sql_grant_privilege_on_database(
            self, privilege: str, database_name: str, role_name: str) -> str:
        """Execute the sql grant privilege on database operation."""
        db = self._identifier(database_name)
        return (
            f"GRANT {self._privilege(privilege)} ON DATABASE {db} "
            f"TO DATABASE ROLE {db}.{self._identifier(role_name)};"
        )

    def sql_grant_privilege_on_all_schemas(
        self,
        privilege: str,
        database_name: str,
        role_name: str,
        revoke_current_grants: bool = False
    ) -> str:
        """Execute the sql grant privilege on all schemas operation."""
        db = self._identifier(database_name)
        role = f"{db}.{self._identifier(role_name)}"
        stmt = (
            f"GRANT {self._privilege(privilege)} ON ALL SCHEMAS IN DATABASE {db} "
            f"TO DATABASE ROLE {role}"
        )
        # OWNERSHIP transfers need dependent grants handled explicitly
        return f"{stmt} REVOKE CURRENT GRANTS;" if revoke_current_grants else f"{stmt};"

    def sql_grant_privilege_on_all_objects(
        self, privilege: str, object_type: str, database_name: str, role_name: str,
        revoke_current_grants: bool = False
    ) -> str:
        """Execute the sql grant privilege on all objects operation."""
        db = self._identifier(database_name)
        role = f"{db}.{self._identifier(role_name)}"
        plural = f"{self._object_type(object_type).upper()}S"
        stmt = (
            f"GRANT {self._privilege(privilege)} ON ALL {plural} IN DATABASE {db} "
            f"TO DATABASE ROLE {role}"
        )
        # Snowflake rejects a bulk OWNERSHIP transfer that does not say what to
        # do with the outstanding grants on the objects being transferred.
        return f"{stmt} REVOKE CURRENT GRANTS;" if revoke_current_grants else f"{stmt};"

    def sql_grant_privilege_on_future_schemas(
            self, privilege: str, database_name: str, role_name: str) -> str:
        """Execute the sql grant privilege on future schemas operation."""
        db = self._identifier(database_name)
        return (
            f"GRANT {self._privilege(privilege)} ON FUTURE SCHEMAS IN DATABASE {db} "
            f"TO DATABASE ROLE {db}.{self._identifier(role_name)};"
        )

    def sql_grant_privilege_on_future_objects(
            self, privilege: str, object_type: str, database_name: str, role_name: str) -> str:
        """Execute the sql grant privilege on future objects operation.

        No REVOKE CURRENT GRANTS counterpart here: the objects do not exist yet,
        so there are no outstanding grants for Snowflake to dispose of.
        """
        db = self._identifier(database_name)
        plural = f"{self._object_type(object_type).upper()}S"
        return (
            f"GRANT {self._privilege(privilege)} ON FUTURE {plural} IN DATABASE {db} "
            f"TO DATABASE ROLE {db}.{self._identifier(role_name)};"
        )

    def get_future_grants_to_database_role(
            self, database_name: str, role_name: str) -> list[dict[str, Any]]:
        """Return the future grants held by a database role."""
        db = self._identifier(database_name)
        return self._fetch_rows(
            f"SHOW FUTURE GRANTS TO DATABASE ROLE {db}.{self._identifier(role_name)}",
            log_failures=False,
        )

    def sql_grant_privilege_to_role(
        self, privilege: str, object_type: str, object_name: str | None, role_name: str
    ) -> str:
        """Execute the sql grant privilege to role operation."""
        target = self._grant_target(object_type, object_name)
        return (
            f"GRANT {self._privilege(privilege)} ON {target} "
            f"TO ROLE {self._identifier(role_name)}"
        )

    def sql_revoke_privilege_from_role(
        self, privilege: str, object_type: str, object_name: str | None, role_name: str
    ) -> str:
        """Execute the sql revoke privilege from role operation."""
        target = self._grant_target(object_type, object_name)
        return (
            f"REVOKE {self._privilege(privilege)} ON {target} "
            f"FROM ROLE {self._identifier(role_name)}"
        )

    def _grant_target(self, object_type: str, object_name: str | None) -> str:
        """Execute the grant target operation."""
        obj_type = self._object_type(object_type)
        if not object_name:
            return obj_type
        return f"{obj_type} {self._qualified_object(object_name)}"

    @staticmethod
    def _privilege(privilege: str) -> str:
        """Privileges are keywords, not values, so they are validated not bound."""
        if not privilege or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_ ]*", privilege.strip()):
            raise ValueError(f"Invalid privilege: {privilege!r}")
        return privilege.strip().upper()

    @staticmethod
    def _object_type(object_type: str) -> str:
        """Execute the object type operation."""
        if not object_type or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_ ]*", object_type.strip()):
            raise ValueError(f"Invalid object type: {object_type!r}")
        return object_type.strip().upper()

    @staticmethod
    def _qualified_object(object_name: str) -> str:
        """Validate a possibly dotted object name, e.g. DB.SCHEMA.TABLE."""
        parts = str(object_name).split(".")
        return ".".join(validate_identifier(p, "object name") for p in parts)

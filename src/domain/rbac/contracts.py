"""RBAC-specific contracts and interfaces"""

from dataclasses import dataclass
from typing import Any, Protocol

from src.domain.rbac.governance_models import (
    GovAccessHierarchyNode,
    GovAccessPrivilege,
    GovManagedDatabase,
)


@dataclass(frozen=True)
class RoleDefinitionDTO:
    """DTO for role definition"""
    role_name: str
    role_scope: str
    access_level: str | None = None
    database_name: str | None = None
    schema_name: str | None = None
    parent_role_name: str | None = None
    is_bespoke: bool = False
    is_enabled: bool = True
    business_owner: str | None = None
    business_justification: str | None = None
    review_frequency_days: int = 90


@dataclass(frozen=True)
class RoleBindingDTO:
    """DTO for role binding"""
    role_name: str
    grantee_type: str  # 'USER' or 'ROLE'
    grantee_name: str
    binding_reason: str | None = None
    is_exception: bool = False
    approved_by: str | None = None
    expiration_date: str | None = None
    revocation_scheduled_for: str | None = None


# ============================================================================
# RBAC REPOSITORIES
# ============================================================================

class RoleRepository(Protocol):
    """Contract for role persistence"""

    def save(self, entity: RoleDefinitionDTO) -> RoleDefinitionDTO:
        """Persist role"""
        ...

    def find_all(self) -> list[RoleDefinitionDTO]:
        """Get all roles"""
        ...

    def find_by_name(self, role_name: str) -> RoleDefinitionDTO | None:
        """Get role by name"""
        ...

    def delete(self, entity_id: str) -> bool:
        """Delete role"""
        ...

    def find_all_names(self) -> list[str]:
        """Get all role names"""
        ...


class RoleBindingRepository(Protocol):
    """Contract for role binding persistence"""

    def save(self, entity: RoleBindingDTO) -> RoleBindingDTO:
        """Persist role binding"""
        ...

    def find_all(self) -> list[RoleBindingDTO]:
        """Get all role bindings"""
        ...

    def find_by_role(self, role_name: str) -> list[RoleBindingDTO]:
        """Get all bindings for a role"""
        ...

    def find_by_grantee(self, grantee_name: str) -> list[RoleBindingDTO]:
        """Get all roles assigned to a grantee"""
        ...

    def delete(self, entity_id: str) -> bool:
        """Delete role binding by composite ID"""
        ...

    def delete_binding(self, role_name: str, grantee_name: str) -> bool:
        """Delete role binding by role and grantee name"""
        ...


# ============================================================================
# RBAC VALIDATORS
# ============================================================================

class RoleValidator(Protocol):
    """Contract for role validation"""

    def validate_definition(self, role: RoleDefinitionDTO) -> list[str]:
        """Validate role definition"""
        ...

    def validate_binding(self, binding: RoleBindingDTO) -> list[str]:
        """Validate role binding"""
        ...

    def validate_hierarchy(self, parent_role: str, child_role: str) -> list[str]:
        """Validate role hierarchy before granting (no cycles, roles exist)"""
        ...

    def check_naming_convention(self, role_name: str) -> bool:
        """Check if name follows convention"""
        ...

    def is_protected_role(self, role_name: str) -> bool:
        """Check if role is system-protected"""
        ...


# ============================================================================
# RBAC EXECUTION
# ============================================================================

class RBACExecutionGateway(Protocol):
    """Contract for executing RBAC changes against the configured database provider"""

    provider: str
    # Provider-specific client/session. Deliberately untyped here so the domain
    # layer does not depend on any infrastructure implementation.
    session: Any | None

    def create_account_role(self, role_name: str, comment: str = "") -> bool:
        """Create account-level role"""
        ...

    def grant_role_to_user(self, role_name: str, user_name: str) -> bool:
        """Grant role to user"""
        ...

    def grant_role_to_role(self, parent_role: str, child_role: str) -> bool:
        """Grant role to role"""
        ...

    def revoke_role_from_user(self, role_name: str, user_name: str) -> bool:
        """Revoke role from user"""
        ...

    def revoke_role_from_role(self, parent_role: str, child_role: str) -> bool:
        """Revoke role from role"""
        ...

    def delete_role(self, role_name: str) -> bool:
        """Delete role"""
        ...

    def get_provider_roles(self) -> list[str]:
        """Fetch all account roles that currently exist in the provider"""
        ...

    def get_actual_role_hierarchy(self) -> dict[str, list[str]]:
        """Fetch current PARENT -> [CHILDREN] hierarchy from the provider"""
        ...

    def get_role_users(self, role_name: str) -> list[str]:
        """Fetch the users the provider currently has this role granted to"""
        ...

    def list_databases(self) -> list[str]:
        """Fetch databases that can hold database roles.

        Catalog inspection is provider-specific, so it belongs here rather than
        in a repository.
        """
        ...

    def list_schemas(self, database_name: str) -> list[str]:
        """Fetch schemas within a database."""
        ...

    def list_tables(self, database_name: str, schema_name: str) -> list[str]:
        """Fetch tables within a database schema."""
        ...

    def list_columns(self, database_name: str, schema_name: str, table_name: str) -> list[str]:
        """Fetch columns within a table."""
        ...


class RoleHierarchyDiscoveryGateway(Protocol):
    """Narrower read-only contract for provider role/hierarchy discovery.

    ``RBACExecutionGateway`` also satisfies this Protocol structurally, but
    ``ReconciliationService`` only ever reads roles/hierarchy -- it never
    issues mutating grant/revoke/create DDL -- so depending on this smaller
    interface (Interface Segregation) keeps its test doubles minimal.
    """

    def get_provider_roles(self) -> list[str]:
        """Fetch all account roles that currently exist in the provider"""
        ...

    def get_actual_role_hierarchy(self) -> dict[str, list[str]]:
        """Fetch current PARENT -> [CHILDREN] hierarchy from the provider"""
        ...


class DatabaseRoleGateway(Protocol):
    """Provider capabilities for database-scoped roles and object grants.

    Kept separate from RBACExecutionGateway so services depend only on the
    capabilities they use. Implementations map these to provider SQL; the domain
    never writes SQL itself.

    The sql_* methods return statements rather than executing them, because the
    deployment plan is shown to users as a preview before being applied.
    """

    provider: str

    # -- catalog and metadata reads ------------------------------------

    def database_exists(self, database_name: str) -> bool:
        """Whether a database is present and visible to the current role."""
        ...

    def list_database_roles(self, database_name: str) -> list[str]:
        """Names of database roles defined in a database."""
        ...

    def get_grants_to_database_role(
            self, database_name: str, role_name: str) -> list[dict[str, Any]]:
        """Privileges held by a database role."""
        ...

    def get_grants_on_database_role(
            self, database_name: str, role_name: str) -> list[dict[str, Any]]:
        """Grants made *of* a database role, i.e. its place in the hierarchy."""
        ...

    def get_role_object_grants(self, role_name: str) -> list[dict[str, Any]]:
        """Object-level privileges granted to an account role."""
        ...

    def get_provider_roles(self) -> list[str]:
        """Account roles that currently exist in the provider."""
        ...

    # -- statement construction ---------------------------------------

    def sql_create_database_role(self, database_name: str, role_name: str) -> str:
        """Statement creating a database role if it does not exist."""
        ...

    def sql_grant_database_role_to_role(
            self, database_name: str, child_role: str, parent_role: str) -> str:
        """Statement granting one database role to another."""
        ...

    def sql_grant_database_role_to_account_role(
            self, database_name: str, role_name: str, account_role_name: str) -> str:
        """Statement granting a database role to an account role.

        Database roles cannot be granted directly to a user; Snowflake
        requires them to land on an account role first, which is then granted
        to whoever needs the access.
        """
        ...

    def sql_grant_privilege_on_database(
            self, privilege: str, database_name: str, role_name: str) -> str:
        """Statement granting a privilege on the database itself."""
        ...

    def sql_grant_privilege_on_all_schemas(
        self, privilege: str, database_name: str, role_name: str,
        revoke_current_grants: bool = False
    ) -> str:
        """Statement granting a privilege on all schemas in a database."""
        ...

    def sql_grant_privilege_on_all_objects(
        self, privilege: str, object_type: str, database_name: str, role_name: str,
        revoke_current_grants: bool = False
    ) -> str:
        """Statement granting a privilege on all objects of a type in a database."""
        ...

    def sql_grant_privilege_on_future_schemas(
            self, privilege: str, database_name: str, role_name: str) -> str:
        """Statement granting a privilege on schemas created in a database later."""
        ...

    def sql_grant_privilege_on_future_objects(
            self, privilege: str, object_type: str, database_name: str, role_name: str) -> str:
        """Statement granting a privilege on objects of a type created later."""
        ...

    def get_future_grants_to_database_role(
            self, database_name: str, role_name: str) -> list[dict[str, Any]]:
        """Future grants held by a database role."""
        ...

    def sql_grant_privilege_to_role(
        self, privilege: str, object_type: str, object_name: str | None, role_name: str
    ) -> str:
        """Statement granting an object privilege to an account role."""
        ...

    def sql_revoke_privilege_from_role(
        self, privilege: str, object_type: str, object_name: str | None, role_name: str
    ) -> str:
        """Statement revoking an object privilege from an account role."""
        ...


# ============================================================================
# DATABASE ROLE GOVERNANCE CONTRACTS
# ============================================================================

class GovernanceRepository(Protocol):
    """Contract for database role governance persistence and discovery"""

    def initialize_governance_tables(self) -> bool:
        """Create and seed governance control tables if missing"""
        ...

    def get_managed_databases(self) -> list[GovManagedDatabase]:
        """Fetch databases explicitly under management"""
        ...

    def get_unmanaged_databases(self) -> list[str]:
        """Fetch standard databases not yet managed"""
        ...

    def list_schemas(self, database_name: str) -> list[str]:
        """Fetch schemas within a database"""
        ...

    def list_tables(self, database_name: str, schema_name: str) -> list[str]:
        """Fetch tables within a database schema"""
        ...

    def list_columns(self, database_name: str, schema_name: str, table_name: str) -> list[str]:
        """Fetch columns within a table"""
        ...

    def get_privilege_matrix(self) -> list[GovAccessPrivilege]:
        """Fetch standardized privilege mappings"""
        ...

    def get_access_hierarchy(self) -> list[GovAccessHierarchyNode]:
        """Fetch standardized hierarchy mappings"""
        ...

    def update_managed_database(self, db_name: str, is_managed: bool) -> bool:
        """Toggle database management status"""
        ...

    def get_standardized_roles_config(self) -> list[dict]:
        """Fetch the account-wide standardized role configuration"""
        ...

    def get_standardized_account_role_mappings(self) -> list[dict]:
        """Fetch the account-role mappings configured for standardized role levels"""
        ...

    def save_standardized_account_role_mapping(
            self, role_id: str, account_role_name: str) -> str | None:
        """Map a standardized role level to an account role. Returns the mapping id, or None."""
        ...

    def delete_standardized_account_role_mapping(self, mapping_id: str) -> bool:
        """Remove a standardized role level -> account role mapping"""
        ...

    def get_standardized_grants_config(self) -> list[dict]:
        """Fetch the account-wide standardized grant configuration"""
        ...

    def save_standardized_role(
            self, role_id: str, layer: str, role_level: str,
            description: str | None = None, is_active: bool = True,
            reason: str | None = None) -> bool:
        """Save or update a standardized role with audit trail"""
        ...

    def save_standardized_grant(
            self, grant_id: str, layer: str, child_level: str,
            parent_level: str, description: str | None = None, is_active: bool = True,
            reason: str | None = None) -> bool:
        """Save or update a standardized grant with audit trail"""
        ...

    def toggle_standardized_role_active(
            self, role_id: str, is_active: bool, reason: str | None = None) -> bool:
        """Toggle a standardized role's active status with audit trail"""
        ...

    def delete_standardized_role(self, role_id: str, reason: str | None = None) -> bool:
        """Delete a standardized role with audit trail"""
        ...

    def delete_standardized_grant(self, grant_id: str, reason: str | None = None) -> bool:
        """Delete a standardized grant with audit trail"""
        ...

    def get_standardized_audit_trail(self, limit: int = 100) -> list[dict]:
        """Fetch audit trail for standardized model changes"""
        ...

    def has_permission_config(self) -> bool:
        """Check if any permissions are configured for standardized roles"""
        ...

    def get_role_permissions(self, role_id: str) -> list[dict]:
        """Fetch permissions assigned to a specific role"""
        ...

    def get_privileges_for_level(self, layer: str, access_level: str) -> list[dict]:
        """Fetch privileges for a specific access level and layer"""
        ...

    def save_role_permission(
        self,
        role_id: str,
        privilege: str,
        child_object_type: str | None = None,
        privilege_type: str = "GRANT"
    ) -> bool:
        """Save or update a role permission with audit trail"""
        ...

    def get_permission_counts(self) -> dict[str, int]:
        """Get counts of total permissions configured for database and schema roles"""
        ...


class DatabaseRoleService(Protocol):
    """Contract for generating and enforcing standardized database roles"""

    def calculate_deployment_plan(self, database_name: str) -> list[str]:
        """Compute the set of DDL statements for a specific database"""
        ...

    def deploy_database_governance(self, database_name: str) -> bool:
        """Execute the deployment plan for a specific database"""
        ...

    def deploy_database_governance_detailed(
            self, database_name: str) -> tuple[bool, int, list[str]]:
        """Execute the deployment plan, returning (success, statements_executed, errors)"""
        ...

    def grant_database_role_to_account_role(
            self, database_name: str, role_name: str, account_role_name: str,
    ) -> tuple[bool, str, str | None]:
        """Grant a deployed database role to an account role.

        Returns (success, sql_statement, error_message).
        """
        ...

    def get_provider_roles(self) -> list[str]:
        """Fetch all account roles that currently exist in the provider"""
        ...

    def get_actual_role_hierarchy(self) -> dict[str, list[str]]:
        """Fetch current PARENT -> [CHILDREN] hierarchy from the provider"""
        ...

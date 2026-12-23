"""Pydantic request/response schemas for the RBAC API.

Extracted from rbac.py, which had grown past a maintainable size. The
endpoint modules import from here so no schema is defined twice.
"""


from typing import Any, Protocol

from pydantic import BaseModel


class HierarchyServiceProtocol(Protocol):
    """Minimum hierarchy capability required by reconciliation endpoints."""

    def build_hierarchy_tree(self, rbac_source: str) -> list[Any]:
        """Build a hierarchy tree for the specified RBAC source."""
        raise NotImplementedError


class RoleDetailsServiceProtocol(Protocol):
    """Minimum role capability required by role-details endpoints."""

    def get_role(self, role_name: str) -> Any:
        """Return the role definition for the specified role name."""
        raise NotImplementedError
    def get_role_bindings(self, role_name: str) -> Any:
        """Return the role bindings for the specified role name."""
        raise NotImplementedError


class RoleGrantsServiceProtocol(Protocol):
    """Minimum grant capability required by role-details endpoints."""

    def get_role_grants(self, role_name: str, /) -> Any:
        """Return the role grants for the specified role name."""
        raise NotImplementedError

# ============================================================================
# PYDANTIC REQUEST/RESPONSE SCHEMAS
# ============================================================================

class CreateRoleRequest(BaseModel):
    """Request to create a new role"""
    role_name: str
    role_scope: str
    access_level: str | None = None
    database_name: str | None = None
    schema_name: str | None = None
    parent_role_name: str | None = None
    is_bespoke: bool = False
    business_owner: str | None = None
    business_justification: str | None = None
    review_frequency_days: int = 90


class RoleDefinition(BaseModel):
    """Role definition response"""
    role_id: str
    role_name: str
    role_type: str
    role_scope: str
    parent_role: str | None = None
    business_owner: str | None = None
    is_enabled: bool
    is_bespoke: bool = False
    business_justification: str | None = None
    review_frequency_days: int | None = None


class RoleDetailsResponse(BaseModel):
    """Operational details for one managed role."""
    role: RoleDefinition
    parent_roles: list[str]
    child_roles: list[str]
    active_users_count: int
    has_expiring_grants: bool
    compliance_status: str
    last_query_execution: str | None = None


class GovernanceCapabilityResponse(BaseModel):
    """Readiness state for a planned RBAC integration."""
    key: str
    label: str
    status: str
    requirement: str
    detail: str
    category: str
    activation_steps: list[str]


class GovernanceReadinessResponse(BaseModel):
    """Capabilities that are active or intentionally blocked pending configuration."""
    capabilities: list[GovernanceCapabilityResponse]


class LifecycleSummaryResponse(BaseModel):
    """RBAC lifecycle workbench summary for role provisioning and review."""
    managed_roles_count: int
    bespoke_roles_count: int
    disabled_roles_count: int
    review_cycles: dict[str, int]


class StageMutationRequest(BaseModel):
    """Request to stage a role/object privilege delta."""
    role_name: str
    object_type: str
    object_name: str
    grants_to_add: list[str] = []
    grants_to_revoke: list[str] = []


class StagedMutationResponse(BaseModel):
    """Response describing a staged mutation awaiting approval."""
    request_id: str
    role_name: str
    object_type: str
    object_name: str
    grants_to_add: list[str]
    grants_to_revoke: list[str]
    requested_by: str
    status: str
    created_at: str


class CreateRoleResponse(BaseModel):
    """Response for role creation"""
    success: bool
    role: RoleDefinition | None = None
    errors: list[str] | None = None


class GrantRoleRequest(BaseModel):
    """Request to grant a role to a user or role"""
    role_name: str
    grantee_type: str  # USER or ROLE
    grantee_name: str
    binding_reason: str | None = None
    is_exception: bool = False
    approved_by: str | None = None


class RoleBinding(BaseModel):
    """Role binding response"""
    binding_id: str
    role_id: str
    user_name: str
    binding_reason: str | None = None
    binding_date: str
    expiration_date: str | None = None
    is_active: bool


class GrantRoleResponse(BaseModel):
    """Response for role grant operation"""
    success: bool
    binding: RoleBinding | None = None
    errors: list[str] | None = None


class OffboardUserRequest(BaseModel):
    """Request to offboard a user"""
    user_name: str
    grace_period_days: int = 0
    reason: str = ""


class OffboardUserResponse(BaseModel):
    """Response for user offboarding"""
    success: bool
    user_name: str | None = None
    revoked_count: int = 0
    scheduled_count: int = 0
    revocation_date: str | None = None
    grace_period_days: int = 0
    errors: list[str] | None = None


class DeployTemplateRequest(BaseModel):
    """Request to deploy an RBAC template"""
    template_type: str
    resolution_strategy: str = "MERGE_AND_APPEND"
    confirmation_text: str | None = None
    requires_mfa: bool = False
    approval_ready: bool = False


class DeployTemplateResponse(BaseModel):
    """Response for template deployment"""
    success: bool
    template_name: str | None = None
    roles_created: int = 0
    grants_applied: int = 0
    role_names: list[str] | None = None
    errors: list[str] | None = None
    actions_taken: list[str] | None = None
    dry_run: bool = False
    unmanaged_roles_count: int = 0
    migration_redirect_recommended: bool = False


class RoleHierarchyNode(BaseModel):
    """Node in role hierarchy tree"""
    role_name: str
    role_scope: str
    parent_role: str | None = None
    is_app_managed: bool = False
    children: list['RoleHierarchyNode'] = []


RoleHierarchyNode.model_rebuild()


class RoleHierarchyResponse(BaseModel):
    """Response for role hierarchy"""
    roles: list[RoleHierarchyNode]
    total_count: int
    # False when there are several roles but no grants between them, which means the caller
    # cannot see the account's role grants (for the app, SECURITY_VIEWER is not switched on).
    grants_visible: bool = True


class DriftItem(BaseModel):
    """Single drift finding"""
    role_name: str
    expected_state: str
    actual_state: str
    severity: str  # CRITICAL, HIGH, MEDIUM, LOW
    details: dict[str, Any]
    # Display fields the Reconciliation tab reads. They default to empty so older callers
    # that only set the fields above still validate.
    id: str = ""
    type: str = ""  # 'missing_role' (control table only) or 'extra_role' (account only)
    description: str = ""
    current_state: str = ""
    remediation_action: str = ""


class GrantItem(BaseModel):
    """One privilege granted to a role"""
    privilege: str
    object_type: str
    object_name: str | None = None
    with_grant_option: bool = False


class RoleReviewResponse(BaseModel):
    """Everything needed to decide whether an account role belongs in the control table"""
    role_name: str
    in_control_table: bool
    is_protected: bool = False
    business_owner: str | None = None
    parent_roles: list[str] = []
    child_roles: list[str] = []
    grants: list[GrantItem] = []
    users: list[str] = []


class AdoptRoleRequest(BaseModel):
    """Request to record an existing account role in the control table"""
    business_owner: str | None = None
    import_user_bindings: bool = True


class AdoptRoleResponse(BaseModel):
    """Result of adopting a role"""
    success: bool
    role_name: str
    parent_role: str | None = None
    bindings_imported: int = 0


class ReconciliationDriftResponse(BaseModel):
    """Response for reconciliation drift status"""
    drift_count: int
    drift_items: list[DriftItem]
    last_reconciliation: str | None = None
    health_score: float  # 0-100


class TemplateInfo(BaseModel):
    """Information about an available template"""
    name: str
    description: str
    documentation: str
    role_count: int
    grant_count: int
    use_cases: list[str]


class TemplatesResponse(BaseModel):
    """Response listing available templates"""
    templates: dict[str, TemplateInfo]
    total_count: int


# ============================================================================
# DATABASE ROLES - REQUEST/RESPONSE SCHEMAS
# ============================================================================

class ManagedDatabase(BaseModel):
    """Managed database response"""
    database_name: str
    is_managed: bool


class ManagedDatabasesResponse(BaseModel):
    """Response listing managed databases"""
    databases: list[ManagedDatabase]
    total_count: int


class UnmanagedDatabasesResponse(BaseModel):
    """Response listing unmanaged databases"""
    databases: list[str]
    total_count: int


class SchemasResponse(BaseModel):
    """Response listing schemas within a database"""
    schemas: list[str]
    total_count: int


class TablesResponse(BaseModel):
    """Response listing tables within a database schema"""
    tables: list[str]
    total_count: int


class ColumnsResponse(BaseModel):
    """Response listing columns within a table"""
    columns: list[str]
    total_count: int


class DatabaseRoleRequest(BaseModel):
    """Request to create/update a database role"""
    role_id: str
    layer: str  # "DATABASE" or "SCHEMA"
    role_level: str  # e.g., OWNER, WRITER, READER, METADATA
    description: str | None = None
    reason: str | None = None


class DatabaseRoleResponse(BaseModel):
    """Response for database role creation/update"""
    role_id: str
    layer: str
    role_level: str
    description: str | None = None
    is_active: bool


class DatabaseRolesResponse(BaseModel):
    """Response listing database roles"""
    roles: list[DatabaseRoleResponse]
    total_count: int


class RolePermissionRequest(BaseModel):
    """Request to add a permission to a role"""
    privilege: str
    child_object_type: str | None = None
    privilege_type: str | None = None


class RolePermissionResponse(BaseModel):
    """Response for permission operation"""
    role_id: str
    privilege: str
    child_object_type: str | None = None
    privilege_type: str | None = None
    status: str


class AvailablePrivilegesResponse(BaseModel):
    """Response listing available privileges for a role"""
    privileges: list[dict[str, Any]]
    total_count: int


class StandardizedRoleResponse(BaseModel):
    """Response for standardized role"""
    role_id: str
    layer: str
    role_level: str
    description: str | None = None
    is_active: bool
    created_at: str | None = None
    updated_at: str | None = None


class StandardizedRolesResponse(BaseModel):
    """Response listing standardized roles"""
    roles: list[StandardizedRoleResponse]
    total_count: int


class StandardizedGrantResponse(BaseModel):
    """Response for standardized grant"""
    grant_id: str
    layer: str
    child_level: str
    parent_level: str
    description: str | None = None
    is_active: bool
    created_at: str | None = None
    updated_at: str | None = None


class StandardizedGrantsResponse(BaseModel):
    """Response listing standardized grants"""
    grants: list[StandardizedGrantResponse]
    total_count: int


class DeploymentPlanResponse(BaseModel):
    """Response for deployment plan"""
    database_name: str
    statements: list[str]
    total_statements: int


class AuditLogEntry(BaseModel):
    """Single audit log entry"""
    audit_id: str
    object_type: str
    object_id: str
    action: str
    changed_by: str
    changed_at: str | None = None
    reason: str | None = None


class AuditTrailResponse(BaseModel):
    """Response listing audit trail"""
    entries: list[AuditLogEntry]
    total_count: int


# ============================================================================
# DATABASE DISCOVERY - REQUEST/RESPONSE SCHEMAS
# ============================================================================

class RoleCount(BaseModel):
    """Count of roles with status"""
    present: int
    total: int
    status: str  # "✓", "⚠️", "❌"


class GrantCount(BaseModel):
    """Count of grants with status"""
    count: int
    present: int | None = None
    total: int | None = None
    status: str  # "✓", "⚠️", "❌"


class DatabaseRoleStatusRow(BaseModel):
    """Single row in database discovery table"""
    database_name: str
    status: str  # "ok", "partial", "missing", "non_standard"
    db_roles: RoleCount
    db_grants: GrantCount
    db_permissions: GrantCount
    schema_roles: RoleCount
    schema_grants: GrantCount
    schema_permissions: GrantCount
    non_standard_roles_count: int


class PermissionCounts(BaseModel):
    """Global permission configuration counts"""
    db_roles_with_perms: int
    schema_roles_with_perms: int
    db_total: int
    schema_total: int


class DatabaseDiscoveryResponse(BaseModel):
    """Response for database discovery with multiple rows"""
    databases: list[DatabaseRoleStatusRow]
    permission_counts: PermissionCounts
    total_count: int


class BulkDatabaseStatusRequest(BaseModel):
    """Request to compute status rows for many databases in one call"""
    database_names: list[str]


class DeployResponse(BaseModel):
    """Response for deployment operation"""
    success: bool
    database_name: str
    statements_executed: int
    failed_statements: int
    message: str
    errors: list[str] | None = None


class AccountRoleMappingResponse(BaseModel):
    """A standardized role level -> account role mapping"""
    mapping_id: str
    role_id: str
    account_role_name: str
    is_active: bool = True


class AccountRoleMappingsResponse(BaseModel):
    """Response listing account role mappings"""
    mappings: list[AccountRoleMappingResponse]
    total_count: int


class AccountRoleMappingRequest(BaseModel):
    """Request to map a standardized role level to an account role"""
    role_id: str
    account_role_name: str


class DatabaseRoleNamesResponse(BaseModel):
    """Response listing the database roles actually deployed in a database"""
    roles: list[str]
    total_count: int


class GrantDatabaseRoleRequest(BaseModel):
    """Request to grant a deployed database role to an account role"""
    role_name: str
    account_role_name: str


class GrantDatabaseRoleResponse(BaseModel):
    """Response for granting a database role to an account role"""
    success: bool
    database_name: str
    role_name: str
    account_role_name: str
    sql: str
    message: str
    errors: list[str] | None = None


class StandardizeResponse(BaseModel):
    """Response for standardization operation"""
    success: bool
    database_name: str
    non_standard_roles: list[str]
    actions_taken: int
    message: str
    errors: list[str] | None = None


class OffboardResponse(BaseModel):
    """Response for offboarding operation"""
    success: bool
    database_name: str
    roles_removed: int
    message: str
    errors: list[str] | None = None


class DatabaseManagementRequest(BaseModel):
    """Request to manage a database"""
    database_name: str
    is_managed: bool


class DatabaseManagementResponse(BaseModel):
    """Response for database management operation"""
    database_name: str
    is_managed: bool
    action: str  # "ADD" or "REMOVE"


class OperationResponse(BaseModel):
    """Generic response for successful operations"""
    success: bool
    message: str
    data: dict[str, Any] | None = None
    errors: list[str] | None = None


# ============================================================================
# AUTO-REVOKE & GUARDRAILS - REQUEST/RESPONSE SCHEMAS
# ============================================================================

class AutoRevokeConfigRequest(BaseModel):
    """Request to update auto-revoke configuration"""
    enabled: bool | None = None
    grace_period_days: int | None = None
    check_frequency_hours: int | None = None
    auto_revoke_on_expiration: bool | None = None
    notify_before_hours: int | None = None
    require_approval: bool | None = None
    max_revocations_per_run: int | None = None


class AutoRevokeConfigResponse(BaseModel):
    """Response for auto-revoke configuration"""
    enabled: bool
    grace_period_days: int
    check_frequency_hours: int
    auto_revoke_on_expiration: bool
    notify_before_hours: int
    require_approval: bool
    max_revocations_per_run: int
    created_at: str
    updated_at: str


class ExpirationStatusResponse(BaseModel):
    """Status of a binding expiration"""
    binding_id: str
    role_name: str
    grantee_name: str
    grantee_type: str
    expiration_date: str
    days_until_expiry: int
    is_expired: bool
    hours_until_notification: int | None = None


class AutoRevokeStatusResponse(BaseModel):
    """Overall auto-revoke status"""
    enabled: bool
    total_bindings: int
    expiring_soon_count: int
    expired_count: int
    config: AutoRevokeConfigResponse
    expiring_soon: list[dict[str, Any]] = []
    expired: list[dict[str, Any]] = []


class AutoRevokeExecutionResponse(BaseModel):
    """Response for auto-revoke execution"""
    success: bool
    revoked_count: int
    failed_count: int
    total_expired: int
    errors: list[str] | None = None
    message: str
    dry_run: bool
    planned_revocations: list[dict[str, str]] | None = None


class GuardrailRuleRequest(BaseModel):
    """Request to create/update a guardrail rule"""
    rule_id: str
    name: str
    description: str
    rule_type: str
    enabled: bool = True
    condition: dict[str, Any] = {}
    action: str = "warn"
    severity: str = "medium"
    created_by: str | None = None
    tags: list[str] = []


class GuardrailRuleResponse(BaseModel):
    """Response for guardrail rule"""
    rule_id: str
    name: str
    description: str
    rule_type: str
    enabled: bool
    condition: dict[str, Any]
    action: str
    severity: str
    created_at: str
    updated_at: str
    created_by: str | None = None
    tags: list[str]


class RuleViolation(BaseModel):
    """A rule violation finding"""
    violation_id: str
    rule_id: str
    rule_name: str
    severity: str
    subject: str
    subject_type: str
    description: str
    details: dict[str, Any]
    created_at: str
    resolved: bool


class GuardrailsStatusResponse(BaseModel):
    """Overall guardrails status"""
    total_rules: int
    enabled_rules: int
    total_violations: int
    unresolved_violations: int
    rules: list[GuardrailRuleResponse] = []
    violations: list[RuleViolation] = []


# ============================================================================
# GRANTS MANAGEMENT - REQUEST/RESPONSE SCHEMAS
# ============================================================================

class GrantInfo(BaseModel):
    """Information about a single grant"""

    privilege: str
    object_type: str
    object_name: str | None = None
    with_grant_option: bool = False


class RoleGrantsResponse(BaseModel):
    """Response for role grants inspection"""

    role_name: str
    grants: list[GrantInfo] = []
    parents: list[str] = []  # Roles that this role is granted TO
    children: list[str] = []  # Roles granted TO this role


class PrivilegeGrantRequest(BaseModel):
    """Request to grant a privilege to a role"""

    privilege: str
    object_type: str
    object_name: str | None = None
    reason: str | None = None


class PrivilegeRevokeRequest(BaseModel):
    """Request to revoke a privilege from a role"""

    privilege: str
    object_type: str
    object_name: str | None = None
    reason: str | None = None


class PrivilegePreviewRequest(BaseModel):
    """Desired privilege set for one role/object pair."""
    object_type: str
    object_name: str | None = None
    desired_privileges: list[str]


class PrivilegePreviewResponse(BaseModel):
    """Provider-backed delta between live and desired privileges."""
    role_name: str
    object_type: str
    object_name: str | None = None
    grants_to_add: list[str]
    grants_to_revoke: list[str]


class BulkGrantRequest(BaseModel):
    """Request for bulk grant operation"""

    grants: list[dict[str, Any]]
    reason: str | None = None


class BulkRevokeRequest(BaseModel):
    """Request for bulk revoke operation"""

    grants: list[dict[str, Any]]
    reason: str | None = None


class BulkOperationResponse(BaseModel):
    """Response for bulk grant/revoke operation"""

    role_name: str
    successful: int
    failed: int
    total: int
    errors: list[str] | None = None
    details: list[dict[str, Any]] | None = None


# ============================================================================
# DRIFT REMEDIATION - REQUEST/RESPONSE SCHEMAS
# ============================================================================

class RemediationPlanResponse(BaseModel):
    """Response for remediation plan generation"""
    success: bool
    plan_id: str | None = None
    total_actions: int = 0
    missing_roles_count: int = 0
    rogue_roles_count: int = 0
    actions: list[dict[str, Any]] = []
    estimated_impact: dict[str, Any] | None = None
    error: str | None = None


class RemediationActionRequest(BaseModel):
    """Single remediation action in request"""
    action_id: str | None = None
    action_type: str  # CREATE_ROLE, DELETE_ROLE, GRANT_ROLE, REVOKE_ROLE
    target: str  # Role name
    details: dict[str, Any] = {}


class SelectiveRemediationRequest(BaseModel):
    """Request for selective remediation of specific drift items"""
    items: list[RemediationActionRequest]
    dry_run: bool = True
    reason: str | None = None


class BulkRemediationRequest(BaseModel):
    """Request for bulk remediation of same-type items"""
    action_type: str  # CREATE_ROLE, DELETE_ROLE, GRANT_ROLE, REVOKE_ROLE
    targets: list[str]  # List of role names to remediate
    dry_run: bool = True
    reason: str | None = None


class FilteredRemediationRequest(BaseModel):
    """Request for filtered remediation based on plan"""
    action_ids: list[str] | None = None  # Specific actions to remediate
    action_types: list[str] | None = None  # Filter by types
    dry_run: bool = True
    reason: str | None = None


class RemediationActionResponse(BaseModel):
    """Single remediation action in response"""
    action_id: str
    action_type: str
    target: str
    details: dict[str, Any] = {}
    status: str  # PENDING, SUCCESS, FAILED, SKIPPED
    error: str | None = None
    dry_run: bool


class RemediationResponse(BaseModel):
    """Response for remediation operation"""
    success: bool
    total_actions: int
    successful_count: int = 0
    failed_count: int = 0
    skipped_count: int = 0
    actions: list[RemediationActionResponse] = []
    errors: list[str] = []
    timestamp: str
    dry_run: bool
    message: str

export interface RoleHierarchyNode {
  role_name: string
  role_scope: string
  parent_role?: string | null
  is_app_managed: boolean
  children: RoleHierarchyNode[]
}

export interface RoleHierarchyResponse {
  roles: RoleHierarchyNode[]
  total_count: number
  // False when the account's role grants could not be read, so the tree has no branches.
  grants_visible?: boolean
}

export interface DriftItem {
  id: string
  role_name: string
  type: 'missing_role' | 'extra_role' | 'permission_mismatch' | 'user_mismatch'
  severity: 'low' | 'medium' | 'high' | 'critical'
  description: string
  current_state: string
  expected_state: string
  actual_state: string
  remediation_action: string
  details?: Record<string, unknown>
}

export interface ReconciliationDriftResponse {
  drift_count: number
  drift_items: DriftItem[]
  last_reconciliation?: string | null
  health_score: number
}

export interface RemediateDriftRequest {
  items: {
    id: string
    type: string
    action: string
  }[]
}

export interface RemediateDriftResponse {
  success: boolean
  message: string
}

export interface CreateRoleRequest {
  role_name: string
  role_scope: string
  access_level?: string | null
  database_name?: string | null
  schema_name?: string | null
  parent_role_name?: string | null
  is_bespoke?: boolean
  business_owner?: string | null
  business_justification?: string | null
  review_frequency_days?: number
}

export interface RoleDefinition {
  role_id: string
  role_name: string
  role_type: string
  role_scope: string
  parent_role?: string | null
  business_owner?: string | null
  is_enabled: boolean
  is_bespoke?: boolean
  business_justification?: string | null
  review_frequency_days?: number | null
}

export interface Role extends RoleDefinition { }

export interface RoleDetails {
  role: RoleDefinition
  parent_roles: string[]
  child_roles: string[]
  active_users_count: number
  has_expiring_grants: boolean
  compliance_status: string
  last_query_execution?: string | null
}

export interface GovernanceCapability {
  key: string
  label: string
  status: 'READY' | 'PLACEHOLDER'
  requirement: string
  detail: string
  category: string
  activation_steps: string[]
}

export interface GovernanceReadinessResponse {
  capabilities: GovernanceCapability[]
}

export interface ExpiringRoleBinding {
  role_name: string
  grantee_name: string
  expiration_date: string
  is_expired: boolean
}

export interface AutoRevokeStatus {
  expiring_soon: ExpiringRoleBinding[]
  expired: ExpiringRoleBinding[]
}

export interface CreateRoleResponse {
  success: boolean
  role?: RoleDefinition | null
  errors?: string[] | null
}

export interface GrantRoleRequest {
  role_name: string
  grantee_type: string
  grantee_name: string
  binding_reason?: string | null
  is_exception?: boolean
  approved_by?: string | null
}

export interface RoleBinding {
  binding_id: string
  role_id: string
  user_name: string
  binding_reason?: string | null
  binding_date: string
  expiration_date?: string | null
  is_active: boolean
}

export interface GrantRoleResponse {
  success: boolean
  binding?: RoleBinding | null
  errors?: string[] | null
}

export interface PrivilegeGrant {
  privilege: string
  object_type: string
  object_name?: string | null
  with_grant_option: boolean
}

export interface RoleGrantsResponse {
  role_name: string
  grants: PrivilegeGrant[]
  parents: string[]
  children: string[]
}

export interface PrivilegeMutation {
  privilege: string
  object_type: string
  object_name?: string | null
}

export interface PrivilegePreview {
  role_name: string
  object_type: string
  object_name?: string | null
  grants_to_add: string[]
  grants_to_revoke: string[]
}

export interface StagedMutation {
  request_id: string
  role_name: string
  object_type: string
  object_name: string
  grants_to_add: string[]
  grants_to_revoke: string[]
  requested_by: string
  status: 'PENDING_APPROVAL'
  created_at: string
}

export interface BulkPrivilegeMutationResponse {
  role_name: string
  successful: number
  failed: number
  total: number
  errors?: string[] | null
}

export interface RoleReference {
  role_name: string
}

export interface OffboardUserRequest {
  user_name: string
  grace_period_days?: number
  reason?: string
  immediate_revoke?: boolean
  clean_ownership?: boolean
}

export interface OffboardUserResponse {
  success: boolean
  user_name?: string | null
  revoked_count: number
  scheduled_count: number
  revocation_date?: string | null
  grace_period_days: number
  errors?: string[] | null
}

export interface DeployTemplateRequest {
  template_type: string
  resolution_strategy?: 'MERGE_AND_APPEND' | 'DRY_RUN_AUDIT'
}

export interface DeployTemplateResponse {
  success: boolean
  template_name?: string | null
  roles_created: number
  grants_applied: number
  role_names?: string[] | null
  actions_taken?: string[] | null
  dry_run: boolean
  unmanaged_roles_count: number
  migration_redirect_recommended: boolean
  errors?: string[] | null
}

export interface TemplateInfo {
  name: string
  description: string
  documentation: string
  role_count: number
  grant_count: number
  use_cases: string[]
}

export interface TemplatesResponse {
  templates: Record<string, TemplateInfo>
  total_count: number
}

export interface UpdateRoleParentRequest {
  new_parent: string | null
  dry_run?: boolean
  sync_provider?: boolean
}

export interface RoleParentChangePreview {
  role_name: string
  old_parent: string | null
  new_parent: string | null
  unchanged: boolean
  provider_statements: string[]
  provider_sync_available: boolean
}

export interface UpdateRoleParentResponse {
  dry_run: boolean
  preview?: RoleParentChangePreview | null
  role?: RoleDefinition | null
  provider_synced: boolean
}

export interface UpdateRoleOwnerResponse {
  role: RoleDefinition
}

export interface RoleReviewGrant {
  privilege: string
  object_type: string
  object_name?: string | null
  with_grant_option: boolean
}

export interface RoleReview {
  role_name: string
  in_control_table: boolean
  is_protected: boolean
  business_owner?: string | null
  parent_roles: string[]
  child_roles: string[]
  grants: RoleReviewGrant[]
  users: string[]
}

export interface AdoptRoleRequest {
  business_owner?: string | null
  import_user_bindings: boolean
}

export interface AdoptRoleResponse {
  success: boolean
  role_name: string
  parent_role?: string | null
  bindings_imported: number
}

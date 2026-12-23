import { BaseApiService } from './BaseApiService'
import { RBACRole } from '@/models/RBACRole'
import type {
  CreateRoleRequest,
  CreateRoleResponse,
  GrantRoleRequest,
  GrantRoleResponse,
  OffboardUserRequest,
  OffboardUserResponse,
  DeployTemplateRequest,
  DeployTemplateResponse,
  RoleHierarchyResponse,
  RoleDefinition,
  RoleDetails,
  RoleReview,
  AdoptRoleRequest,
  AdoptRoleResponse,
  AutoRevokeStatus,
  GovernanceReadinessResponse,
  ReconciliationDriftResponse,
  RemediateDriftRequest,
  RemediateDriftResponse,
  TemplatesResponse,
  RoleGrantsResponse,
  PrivilegeMutation,
  PrivilegePreview,
  StagedMutation,
  UpdateRoleParentRequest,
  UpdateRoleParentResponse,
  UpdateRoleOwnerResponse,
  BulkPrivilegeMutationResponse,
} from '@/types/rbac'

export class RBACService extends BaseApiService {
  protected readonly basePath = '/api/v1/rbac'

  public async getRoles(): Promise<RBACRole[]> {
    const response = await this.get<RoleDefinition[]>('/roles')
    return response.data.map(role => new RBACRole(role))
  }

  public async createRole(data: CreateRoleRequest) {
    const response = await this.post<CreateRoleResponse>('/roles', data)
    return response.data
  }

  public async archiveRole(roleName: string) {
    const response = await this.post<CreateRoleResponse>(`/roles/${encodeURIComponent(roleName)}/archive`)
    return response.data
  }

  public async updateRoleParent(roleName: string, request: UpdateRoleParentRequest) {
    const response = await this.put<UpdateRoleParentResponse>(
      `/roles/${encodeURIComponent(roleName)}/parent`,
      request,
    )
    return response.data
  }

  public async updateRoleOwner(roleName: string, businessOwner: string) {
    const response = await this.put<UpdateRoleOwnerResponse>(
      `/roles/${encodeURIComponent(roleName)}/owner`,
      { business_owner: businessOwner },
    )
    return response.data
  }

  public async grantRole(data: GrantRoleRequest) {
    const response = await this.post<GrantRoleResponse>('/roles/grant', data)
    return response.data
  }

  public async offboardUser(data: OffboardUserRequest) {
    const response = await this.post<OffboardUserResponse>('/users/offboard', data)
    return response.data
  }

  public async deployTemplate(data: DeployTemplateRequest) {
    const response = await this.post<DeployTemplateResponse>('/templates/deploy', data)
    return response.data
  }

  public async getRoleHierarchy() {
    const response = await this.get<RoleHierarchyResponse>('/roles/hierarchy')
    return response.data
  }

  public async getRoleDetails(roleName: string) {
    const response = await this.get<RoleDetails>(`/roles/${encodeURIComponent(roleName)}/details`)
    return response.data
  }

  public async getRoleReview(roleName: string) {
    const response = await this.get<RoleReview>(`/roles/${encodeURIComponent(roleName)}/review`)
    return response.data
  }

  public async adoptRole(roleName: string, data: AdoptRoleRequest) {
    const response = await this.post<AdoptRoleResponse>(
      `/roles/${encodeURIComponent(roleName)}/adopt`,
      data,
    )
    return response.data
  }

  public async getAutoRevokeStatus() {
    const response = await this.get<AutoRevokeStatus>('/auto-revoke/status')
    return response.data
  }

  public async getGovernanceReadiness() {
    const response = await this.get<GovernanceReadinessResponse>('/governance-readiness')
    return response.data
  }

  public async getReconciliationDrift() {
    const response = await this.get<ReconciliationDriftResponse>('/reconciliation/drift')
    return response.data
  }

  public async remediateDrift(data: RemediateDriftRequest) {
    const response = await this.post<RemediateDriftResponse>('/reconciliation/remediate', data)
    return response.data
  }

  public async getTemplates() {
    const response = await this.get<TemplatesResponse>('/templates')
    return response.data
  }

  public async getRoleGrants(roleName: string) {
    const response = await this.get<RoleGrantsResponse>(`/roles/${encodeURIComponent(roleName)}/grants`)
    return response.data
  }

  public async previewRoleGrants(roleName: string, objectType: string, objectName: string, desiredPrivileges: string[]) {
    const response = await this.post<PrivilegePreview>(`/roles/${encodeURIComponent(roleName)}/grants/preview`, {
      object_type: objectType,
      object_name: objectName,
      desired_privileges: desiredPrivileges,
    })
    return response.data
  }

  public async stageMutation(request: Omit<StagedMutation, 'request_id' | 'requested_by' | 'status' | 'created_at'>) {
    const response = await this.post<StagedMutation>('/mutation', request)
    return response.data
  }

  public async getStagedMutations() {
    const response = await this.get<StagedMutation[]>('/mutation')
    return response.data
  }

  public async addRoleGrants(roleName: string, grants: PrivilegeMutation[], reason?: string) {
    const response = await this.post<BulkPrivilegeMutationResponse>(
      `/roles/${encodeURIComponent(roleName)}/grants/add-bulk`,
      { grants, reason },
    )
    return response.data
  }

  public async revokeRoleGrants(roleName: string, grants: PrivilegeMutation[], reason?: string) {
    const response = await this.post<BulkPrivilegeMutationResponse>(
      `/roles/${encodeURIComponent(roleName)}/grants/revoke-bulk`,
      { grants, reason },
    )
    return response.data
  }
}

export const rbacService = new RBACService()

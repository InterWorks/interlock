export const rbacQueryKeys = {
  all: ['rbac'] as const,
  roles: () => [...rbacQueryKeys.all, 'roles'] as const,
  roleDetails: (roleName: string) => [...rbacQueryKeys.all, 'role-details', roleName] as const,
  roleReview: (roleName: string) => [...rbacQueryKeys.all, 'role-review', roleName] as const,
  roleHierarchy: () => [...rbacQueryKeys.all, 'hierarchy'] as const,
  reconciliationDrift: () => [...rbacQueryKeys.all, 'drift'] as const,
  templates: () => [...rbacQueryKeys.all, 'templates'] as const,
  autoRevokeStatus: () => [...rbacQueryKeys.all, 'auto-revoke-status'] as const,
  governanceReadiness: () => [...rbacQueryKeys.all, 'governance-readiness'] as const,
  stagedMutations: () => [...rbacQueryKeys.all, 'staged-mutations'] as const,
}

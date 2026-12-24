import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useServices } from '@/contexts/ServiceContext'
import { rbacQueryKeys } from '@/api/query-keys'
import type { RBACRole } from '@/models/RBACRole'
import type {
  AdoptRoleRequest,
  CreateRoleRequest,
  GrantRoleRequest,
  OffboardUserRequest,
  DeployTemplateRequest,
  RemediateDriftRequest,
  UpdateRoleParentRequest,
} from '@/types/rbac'

export function useRoles() {
  const { rbacService } = useServices()
  return useQuery<RBACRole[]>({
    queryKey: rbacQueryKeys.roles(),
    queryFn: () => rbacService.getRoles(),
    staleTime: 300000,           // 5 minutes
    gcTime: 600000,              // 10 minutes
    refetchOnWindowFocus: false,
    refetchOnMount: false,
  })
}

export function useRoleHierarchy() {
  const { rbacService } = useServices()
  return useQuery({
    queryKey: rbacQueryKeys.roleHierarchy(),
    queryFn: () => rbacService.getRoleHierarchy(),
    staleTime: 60000,            // 1 minute fresh
    gcTime: 300000,             // 5 minutes
    refetchOnWindowFocus: false,
  })
}

export function useRoleDetails(roleName: string | null) {
  const { rbacService } = useServices()
  return useQuery({
    queryKey: rbacQueryKeys.roleDetails(roleName || ''),
    queryFn: () => rbacService.getRoleDetails(roleName || ''),
    enabled: !!roleName,
    staleTime: 30000,
  })
}

export function useRoleReview(roleName: string | null) {
  const { rbacService } = useServices()
  return useQuery({
    queryKey: rbacQueryKeys.roleReview(roleName || ''),
    queryFn: () => rbacService.getRoleReview(roleName || ''),
    enabled: !!roleName,
    staleTime: 0,                // always read the live grants when a review is opened
    refetchOnWindowFocus: false,
  })
}

export function useAdoptRole() {
  const { rbacService } = useServices()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ roleName, request }: { roleName: string; request: AdoptRoleRequest }) =>
      rbacService.adoptRole(roleName, request),
    onSuccess: (_result, { roleName }) => {
      // The role is now managed, so the tree colours, drift list and role lists all change.
      queryClient.invalidateQueries({ queryKey: rbacQueryKeys.roleReview(roleName) })
      queryClient.invalidateQueries({ queryKey: rbacQueryKeys.roleDetails(roleName) })
      queryClient.invalidateQueries({ queryKey: rbacQueryKeys.roleHierarchy() })
      queryClient.invalidateQueries({ queryKey: rbacQueryKeys.reconciliationDrift() })
      queryClient.invalidateQueries({ queryKey: rbacQueryKeys.roles() })
    },
  })
}

export function useReconciliationDrift() {
  const { rbacService } = useServices()
  return useQuery({
    queryKey: rbacQueryKeys.reconciliationDrift(),
    queryFn: () => rbacService.getReconciliationDrift(),
    staleTime: 300000,           // 5 minutes
    gcTime: 600000,              // 10 minutes
    refetchOnWindowFocus: false,
  })
}

export function useAutoRevokeStatus() {
  const { rbacService } = useServices()
  return useQuery({
    queryKey: rbacQueryKeys.autoRevokeStatus(),
    queryFn: () => rbacService.getAutoRevokeStatus(),
    staleTime: 30000,
  })
}

export function useGovernanceReadiness() {
  const { rbacService } = useServices()
  return useQuery({
    queryKey: rbacQueryKeys.governanceReadiness(),
    queryFn: () => rbacService.getGovernanceReadiness(),
    staleTime: 300000,
  })
}

export function useStagedMutations() {
  const { rbacService } = useServices()
  return useQuery({
    queryKey: rbacQueryKeys.stagedMutations(),
    queryFn: () => rbacService.getStagedMutations(),
    staleTime: 30000,
  })
}

export function useTemplates() {
  const { rbacService } = useServices()
  return useQuery({
    queryKey: rbacQueryKeys.templates(),
    queryFn: () => rbacService.getTemplates(),
    staleTime: 60000,
  })
}

export function useCreateRole() {
  const { rbacService } = useServices()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (request: CreateRoleRequest) => rbacService.createRole(request),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: rbacQueryKeys.roleHierarchy() })
    },
  })
}

export function useArchiveRole() {
  const { rbacService } = useServices()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (roleName: string) => rbacService.archiveRole(roleName),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: rbacQueryKeys.roles() })
      queryClient.invalidateQueries({ queryKey: rbacQueryKeys.roleHierarchy() })
      queryClient.invalidateQueries({ queryKey: rbacQueryKeys.reconciliationDrift() })
    },
  })
}

function invalidateRoleViews(queryClient: ReturnType<typeof useQueryClient>) {
  queryClient.invalidateQueries({ queryKey: rbacQueryKeys.roles() })
  queryClient.invalidateQueries({ queryKey: rbacQueryKeys.roleHierarchy() })
  queryClient.invalidateQueries({ queryKey: rbacQueryKeys.reconciliationDrift() })
}

/** Preview (dry_run) or apply a role parent change. */
export function useUpdateRoleParent() {
  const { rbacService } = useServices()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ roleName, request }: { roleName: string; request: UpdateRoleParentRequest }) =>
      rbacService.updateRoleParent(roleName, request),
    onSuccess: (data) => {
      if (!data.dry_run) invalidateRoleViews(queryClient)
    },
  })
}

export function useUpdateRoleOwner() {
  const { rbacService } = useServices()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ roleName, businessOwner }: { roleName: string; businessOwner: string }) =>
      rbacService.updateRoleOwner(roleName, businessOwner),
    onSuccess: () => invalidateRoleViews(queryClient),
  })
}

export function useGrantRole() {
  const { rbacService } = useServices()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (request: GrantRoleRequest) => rbacService.grantRole(request),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: rbacQueryKeys.roleHierarchy() })
      queryClient.invalidateQueries({ queryKey: rbacQueryKeys.reconciliationDrift() })
    },
  })
}

export function useOffboardUser() {
  const { rbacService } = useServices()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (request: OffboardUserRequest) => rbacService.offboardUser(request),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: rbacQueryKeys.roleHierarchy() })
    },
  })
}

export function useDeployTemplate() {
  const { rbacService } = useServices()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (request: DeployTemplateRequest) => rbacService.deployTemplate(request),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: rbacQueryKeys.roleHierarchy() })
      queryClient.invalidateQueries({ queryKey: rbacQueryKeys.reconciliationDrift() })
    },
  })
}

export function useRemediateDrift() {
  const { rbacService } = useServices()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (request: RemediateDriftRequest) => rbacService.remediateDrift(request),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: rbacQueryKeys.reconciliationDrift() })
      queryClient.invalidateQueries({ queryKey: rbacQueryKeys.roleHierarchy() })
    },
  })
}

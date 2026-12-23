import { render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import AccountRolesTree from '@/components/rbac/account-roles/AccountRolesTree'

const state = vi.hoisted(() => ({
  hierarchy: undefined as unknown,
}))

vi.mock('@/hooks/useRBAC', () => ({
  useRoleHierarchy: () => ({ data: state.hierarchy, isLoading: false }),
  useReconciliationDrift: () => ({ data: undefined }),
  useAutoRevokeStatus: () => ({ data: undefined }),
  useArchiveRole: () => ({ mutate: vi.fn(), isPending: false }),
  useRoleDetails: () => ({ data: undefined, isLoading: false }),
  useRoleReview: () => ({ data: undefined, isLoading: false, error: null }),
  useAdoptRole: () => ({ mutate: vi.fn(), reset: vi.fn(), isPending: false, isError: false }),
}))
// The graph library needs a real layout engine; the banner does not.
vi.mock('reactflow', () => ({
  default: () => <div data-testid="graph" />,
  Background: () => null,
  Controls: () => null,
  MiniMap: () => null,
  Handle: () => null,
  Position: { Top: 'top', Bottom: 'bottom' },
}))
vi.mock('reactflow/dist/style.css', () => ({}))
vi.mock('@/utils/layout', () => ({ getLayoutedElements: (nodes: unknown[], edges: unknown[]) => ({ nodes, edges }) }))
vi.mock('@/components/rbac/account-roles/QuickStartTemplates', () => ({ default: () => null }))
vi.mock('@/components/rbac/account-roles/RoleDetailsModal', () => ({ default: () => null }))

const role = (name: string) => ({ role_name: name, role_scope: 'ACCOUNT', is_app_managed: false, children: [] })

describe('AccountRolesTree grants banner', () => {
  beforeEach(() => {
    state.hierarchy = undefined
  })

  it('tells the user to switch on SECURITY_VIEWER when role grants are not visible', () => {
    state.hierarchy = { roles: [role('A'), role('B')], total_count: 2, grants_visible: false }
    render(<AccountRolesTree />)

    const alert = screen.getByRole('alert')
    expect(alert).toHaveTextContent('Role grants are not visible')
    expect(alert).toHaveTextContent('SECURITY_VIEWER')
  })

  it('shows no banner when the grants are visible', () => {
    state.hierarchy = { roles: [role('A')], total_count: 1, grants_visible: true }
    render(<AccountRolesTree />)

    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('shows no banner for an older API response without the flag', () => {
    state.hierarchy = { roles: [role('A')], total_count: 1 }
    render(<AccountRolesTree />)

    expect(screen.queryByRole('alert')).toBeNull()
  })
})

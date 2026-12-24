import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { RoleReviewModal } from '@/components/rbac/account-roles/RoleReviewModal'

const state = vi.hoisted(() => ({
  review: undefined as unknown,
  adopted: undefined as unknown,
  mutate: vi.fn(),
}))

vi.mock('@/hooks/useRBAC', () => ({
  useRoleReview: () => ({ data: state.review, isLoading: false, error: null }),
  useAdoptRole: () => ({
    mutate: state.mutate,
    reset: vi.fn(),
    isPending: false,
    isError: false,
    error: null,
    data: state.adopted,
  }),
}))

const review = (overrides: Record<string, unknown> = {}) => ({
  role_name: 'ANALYST',
  in_control_table: false,
  is_protected: false,
  business_owner: null,
  parent_roles: ['SYSADMIN'],
  child_roles: [],
  grants: [{ privilege: 'USAGE', object_type: 'WAREHOUSE', object_name: 'WH', with_grant_option: false }],
  users: ['ALICE', 'BOB'],
  ...overrides,
})

describe('RoleReviewModal', () => {
  beforeEach(() => {
    state.review = review()
    state.adopted = undefined
    state.mutate.mockClear()
  })

  it('shows the role details', () => {
    render(<RoleReviewModal roleName="ANALYST" onClose={vi.fn()} />)
    expect(screen.getByText('SYSADMIN')).toBeInTheDocument()
    expect(screen.getByText('ALICE')).toBeInTheDocument()
    expect(screen.getByText('USAGE')).toBeInTheDocument()
  })

  it('adopts the role with the owner and user choice', () => {
    render(<RoleReviewModal roleName="ANALYST" onClose={vi.fn()} />)
    fireEvent.change(screen.getByPlaceholderText('owner@company.com'), { target: { value: ' me@x.com ' } })
    fireEvent.click(screen.getByRole('button', { name: 'Add to control table' }))
    expect(state.mutate).toHaveBeenCalledWith({
      roleName: 'ANALYST',
      request: { business_owner: 'me@x.com', import_user_bindings: true },
    })
  })

  it('offers no add button for a role already in the control table', () => {
    state.review = review({ in_control_table: true })
    render(<RoleReviewModal roleName="ANALYST" onClose={vi.fn()} />)
    expect(screen.queryByRole('button', { name: 'Add to control table' })).toBeNull()
    expect(screen.getByText(/already in the control table/)).toBeInTheDocument()
  })

  it('confirms after a successful add', () => {
    state.adopted = { success: true, role_name: 'ANALYST', parent_role: 'SYSADMIN', bindings_imported: 2 }
    render(<RoleReviewModal roleName="ANALYST" onClose={vi.fn()} />)
    expect(screen.getByRole('status')).toHaveTextContent('2 user assignments recorded')
  })
})

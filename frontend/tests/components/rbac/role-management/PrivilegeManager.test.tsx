import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { PrivilegeManager } from '@/components/rbac/role-management/PrivilegeManager'

const getRoleGrants = vi.hoisted(() =>
  vi.fn().mockResolvedValue({
    grants: [{ privilege: 'USAGE', object_type: 'WAREHOUSE', object_name: 'WH', with_grant_option: false }],
  }),
)

vi.mock('@/contexts/ServiceContext', () => ({ useServices: () => ({ rbacService: { getRoleGrants } }) }))
vi.mock('@/hooks/useRBAC', () => ({ useRoles: () => ({ data: [] }) }))
vi.mock('@tanstack/react-query', () => ({ useQueryClient: () => ({ invalidateQueries: vi.fn() }) }))
vi.mock('react-hot-toast', () => ({ toast: { success: vi.fn(), error: vi.fn() } }))

describe('PrivilegeManager', () => {
  it('lists current grants as soon as the role is known and marks them in the matrix', async () => {
    render(<PrivilegeManager selectedRole="ANALYST" />)
    const panel = await screen.findByTestId('current-grants')
    expect(panel).toHaveTextContent('WH')
    fireEvent.click(screen.getByText('WH'))
    await waitFor(() => expect(screen.getByText('Granted')).toBeInTheDocument())
    expect(getRoleGrants).toHaveBeenCalledWith('ANALYST')
  })
})

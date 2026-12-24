import { useCallback, useMemo, useState } from 'react'
import ReactFlow, { Node, Edge, Background, Controls, MiniMap, Handle, Position } from 'reactflow'
import 'reactflow/dist/style.css'
import { useArchiveRole, useAutoRevokeStatus, useRoleDetails, useRoleHierarchy, useReconciliationDrift } from '@/hooks/useRBAC'
import { Loader, Settings, Users, GitBranch, Eye, Copy, X, Shield, Search, Zap, Lightbulb, Package, ChevronDown, ChevronUp, AlertTriangle } from 'lucide-react'
import { getLayoutedElements } from '@/utils/layout'
import RoleDetailsModal from './RoleDetailsModal'
import { TabHeader } from '../../ui/TabHeader'
import QuickStartTemplates from './QuickStartTemplates'
import { RoleReviewModal } from './RoleReviewModal'
import { Modal } from '@/components/ui/Modal'
import { PrivilegeManager } from '../role-management/PrivilegeManager'
import { GrantRoleForm } from '../role-management/GrantRoleForm'
import { CreateManagedRoleForm } from '../role-management/CreateManagedRoleForm'

interface RoleNode {
  role_name: string
  role_scope: string
  parent_role?: string | null
  is_app_managed: boolean
  children: RoleNode[]
}

interface AccountRolesTreeProps {
  onNavigateToTab?: (tabId: string, data?: { focusRole?: string }) => void
}

interface RoleNodeData {
  role_name: string
  role_scope?: string
  onClick: () => void
}

const SYSTEM_ROLES = new Set(['ACCOUNTADMIN', 'SECURITYADMIN', 'USERADMIN', 'SYSADMIN', 'PUBLIC', 'ORGADMIN', 'SNOWFLAKE_LEARNING_ROLE'])
const LARGE_HIERARCHY_THRESHOLD = 500
const COLLAPSE_DEPTH = 2

// Drop an edge A->C when C is still reachable from A through other roles.
// Reachability (and so effective access) is unchanged; only shortcut lines go.
const removeRedundantEdges = (edges: Edge[]): Edge[] => {
  const adjacency = new Map<string, string[]>()
  edges.forEach((e) => adjacency.set(e.source, [...(adjacency.get(e.source) ?? []), e.target]))

  const reachableIndirectly = (source: string, target: string): boolean => {
    const seen = new Set<string>([source])
    const stack = (adjacency.get(source) ?? []).filter((n) => n !== target)
    while (stack.length) {
      const node = stack.pop() as string
      if (node === target) return true
      if (seen.has(node)) continue
      seen.add(node)
      stack.push(...(adjacency.get(node) ?? []))
    }
    return false
  }

  return edges.filter((e) => !reachableIndirectly(e.source, e.target))
}

// Define custom node component to include ReactFlow target & source handles
const CustomRoleNode = ({ data }: { data: RoleNodeData }) => {
  return (
    <div
      className="p-2 cursor-pointer font-medium text-white drop-shadow-lg text-center h-full w-full flex flex-col justify-center"
      onClick={data.onClick}
    >
      <Handle type="target" position={Position.Top} className="w-2 h-2 !bg-slate-400" />
      <div className="text-sm font-bold truncate">{data.role_name}</div>
      <div className="text-xs opacity-90 truncate">{data.role_scope || 'ACCOUNT'}</div>
      <Handle type="source" position={Position.Bottom} className="w-2 h-2 !bg-slate-400" />
    </div>
  )
}

const nodeTypes = { roleNode: CustomRoleNode }

export default function AccountRolesTree({ onNavigateToTab }: AccountRolesTreeProps) {
  // State
  const [selectedRole, setSelectedRole] = useState<string | null>(null)
  const [detailsOpen, setDetailsOpen] = useState(false)
  const [roleSearch, setRoleSearch] = useState('')
  const [userSearch, setUserSearch] = useState('')
  const [objectSearch, setObjectSearch] = useState('')
  const [lineageOnly, setLineageOnly] = useState(false)
  const [temporaryGrantOverlay, setTemporaryGrantOverlay] = useState(false)
  const [showAllBranches, setShowAllBranches] = useState(false)
  const [simplifyLinks, setSimplifyLinks] = useState(true)
  const [driftOverlay, setDriftOverlay] = useState(false)
  const [showQuickStartTemplates, setShowQuickStartTemplates] = useState(false)
  const [reviewRole, setReviewRole] = useState<string | null>(null)
  const [activeAction, setActiveAction] = useState<'grants' | 'assign' | 'add-child' | 'clone' | null>(null)

  // Data fetching
  const { data: hierarchyData, isLoading } = useRoleHierarchy()
  const { data: driftData } = useReconciliationDrift()
  const { data: autoRevokeStatus } = useAutoRevokeStatus()
  const archiveRole = useArchiveRole()

  const allRoles = useMemo(() => {
    if (!hierarchyData?.roles || !Array.isArray(hierarchyData.roles)) return []

    // A role granted to several parents appears several times in the tree; count it once.
    const roles: RoleNode[] = []
    const seen = new Set<string>()
    const collectRoles = (node: RoleNode) => {
      if (node && node.role_name) {
        if (!seen.has(node.role_name)) {
          seen.add(node.role_name)
          roles.push(node)
        }
        if (node.children && Array.isArray(node.children)) {
          node.children.forEach(collectRoles)
        }
      }
    }

    hierarchyData.roles.forEach(collectRoles)
    return roles
  }, [hierarchyData])

  const selectedRoleNode = allRoles.find((role) => role.role_name === selectedRole)
  const isLargeHierarchy = allRoles.length > LARGE_HIERARCHY_THRESHOLD
  const { data: roleDetails, isLoading: isLoadingRoleDetails } = useRoleDetails(
    selectedRoleNode?.is_app_managed ? selectedRole : null,
  )

  const lineageRoleNames = useMemo(() => {
    if (!lineageOnly || !selectedRole) return null

    const included = new Set<string>()
    const includeDescendants = (role: RoleNode) => {
      included.add(role.role_name)
      role.children?.forEach(includeDescendants)
    }
    const visit = (role: RoleNode, ancestors: string[]) => {
      if (role.role_name === selectedRole) {
        ancestors.forEach((ancestor) => included.add(ancestor))
        includeDescendants(role)
        return
      }
      role.children?.forEach((child) => visit(child, [...ancestors, role.role_name]))
    }

    hierarchyData?.roles?.forEach((role) => visit(role, []))
    return included
  }, [hierarchyData, lineageOnly, selectedRole])

  // Calculate colors based on role type and overlay mode
  const temporaryGrantRoles = useMemo(() => new Set([
    ...(autoRevokeStatus?.expiring_soon || []),
    ...(autoRevokeStatus?.expired || []),
  ].map((binding) => binding.role_name.toUpperCase())), [autoRevokeStatus])

  const driftedRoles = useMemo(() => new Set(
    (driftData?.drift_items || []).map((item) => item.role_name.toUpperCase()),
  ), [driftData])

  const getRoleColor = useCallback((roleName: string, isAppManaged: boolean): string => {
    const isSystemRole = SYSTEM_ROLES.has(roleName.toUpperCase())

    if (isSystemRole) return '#8b5cf6'
    if (driftOverlay && driftedRoles.has(roleName.toUpperCase())) return '#ef4444'
    if (temporaryGrantOverlay && temporaryGrantRoles.has(roleName.toUpperCase())) return '#f59e0b'

    return isAppManaged ? '#3b82f6' : '#ef4444'
  }, [driftOverlay, driftedRoles, temporaryGrantOverlay, temporaryGrantRoles])

  // Build ReactFlow nodes and edges
  const { nodes, edges } = useMemo(() => {
    const rawNodes: Node[] = []
    const rawEdges: Edge[] = []
    const processedNodes = new Set<string>()

    const isHighlighted = (roleName: string): boolean => {
      if (roleSearch) {
        return roleName.toLowerCase().includes(roleSearch.toLowerCase())
      }
      return true
    }

    const processNode = (role: RoleNode, parentId: string | null, depth: number) => {
      if (!role || !role.role_name) return
      if (lineageRoleNames && !lineageRoleNames.has(role.role_name)) return

      const highlighted = isHighlighted(role.role_name)
      const nodeId = `role-${role.role_name}`

      if (!processedNodes.has(nodeId)) {
        processedNodes.add(nodeId)
        rawNodes.push({
          id: nodeId,
          type: 'roleNode',
          data: {
            role_name: role.role_name,
            role_scope: role.role_scope,
            onClick: () => setSelectedRole(role.role_name),
          },
          position: { x: 0, y: 0 },
          style: {
            background: getRoleColor(role.role_name, role.is_app_managed),
            border: '2px solid',
            borderColor: selectedRole === role.role_name ? '#fbbf24' : '#cbd5e1',
            borderRadius: '8px',
            padding: '0',
            width: 180,
            height: 70,
            opacity: highlighted ? 1 : 0.4,
          },
        })
      }

      if (parentId) {
        const edgeId = `edge-${parentId}-${nodeId}`
        const touchesSelected = selectedRole !== null
          && (parentId === `role-${selectedRole}` || nodeId === `role-${selectedRole}`)
        if (!rawEdges.some((e) => e.id === edgeId)) {
          rawEdges.push({
            id: edgeId,
            source: parentId,
            target: nodeId,
            type: 'smoothstep',
            animated: highlighted,
            style: {
              stroke: touchesSelected ? '#fbbf24' : highlighted ? '#0ea5e9' : '#cbd5e1',
              strokeWidth: touchesSelected ? 3 : highlighted ? 1.5 : 1,
              opacity: selectedRole && !touchesSelected ? 0.35 : 1,
              strokeDasharray: '5 5',
            },
          })
        }
      }

      if (role.children && Array.isArray(role.children) && (!isLargeHierarchy || showAllBranches || depth < COLLAPSE_DEPTH || lineageOnly)) {
        role.children.forEach((child) => {
          processNode(child, nodeId, depth + 1)
        })
      }
    }

    if (hierarchyData?.roles) {
      hierarchyData.roles.forEach((role) => {
        processNode(role, null, 0)
      })
    }

    // Apply vertical hierarchy layout (TB = Top to Bottom)
    return getLayoutedElements(rawNodes, simplifyLinks ? removeRedundantEdges(rawEdges) : rawEdges, 'TB')
  }, [hierarchyData, roleSearch, selectedRole, lineageRoleNames, getRoleColor, isLargeHierarchy, showAllBranches, lineageOnly, simplifyLinks])

  if (isLoading) {
    return (
      <div className="flex items-center justify-center h-96 card">
        <div className="text-center">
          <Loader className="animate-spin mx-auto mb-4" size={32} />
          <p className="text-slate-600">Loading role hierarchy...</p>
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <TabHeader
        title="Role Explorer & Control Hub"
        description="Click on any node in the tree to manage its hierarchy, mutate permissions, or assign users."
        icon={<GitBranch className="text-primary-600" size={24} />}
        actions={
          <button
            type="button"
            onClick={() => setShowQuickStartTemplates((visible) => !visible)}
            aria-expanded={showQuickStartTemplates}
            className="flex shrink-0 items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-600 shadow-sm transition-colors hover:border-primary-300 hover:text-primary-600 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:border-primary-700 dark:hover:text-primary-400"
          >
            {showQuickStartTemplates ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
            <Package size={16} />
            <span>Quick Start Templates</span>
          </button>
        }
      />

      {hierarchyData?.grants_visible === false && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-900/20 dark:text-amber-200"
        >
          <AlertTriangle size={18} className="mt-0.5 shrink-0" />
          <div>
            <p className="font-semibold">Role grants are not visible, so roles cannot be shown as a tree.</p>
            <p className="mt-1">
              In Snowsight, open InterLock, go to Permissions, then Role grants for SNOWFLAKE
              database, and switch on SECURITY_VIEWER. Or run{' '}
              <code className="rounded bg-amber-100 px-1 dark:bg-amber-900/40">
                GRANT DATABASE ROLE SNOWFLAKE.SECURITY_VIEWER TO APPLICATION &lt;app_name&gt;;
              </code>{' '}
              as ACCOUNTADMIN. New grants can take a few hours to appear.
            </p>
          </div>
        </div>
      )}

      {showQuickStartTemplates && (
        <div className="card p-0">
          <QuickStartTemplates embedded />
        </div>
      )}

      {/* Filters */}
      <div className="card">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {/* Role Search */}
          <div>
            <label className="flex items-center gap-2 text-sm font-medium text-slate-700 dark:text-slate-300 mb-2">
              <Shield size={14} className="text-primary-600" />
              Focus on Role
            </label>
            <input
              type="text"
              placeholder="Search roles..."
              value={roleSearch}
              onChange={(e) => setRoleSearch(e.target.value)}
              className="w-full px-3 py-2 border border-slate-300 dark:border-slate-600 rounded-lg bg-white dark:bg-slate-800 text-slate-900 dark:text-white"
            />
          </div>

          {/* Object Search */}
          <div>
            <label className="flex items-center gap-2 text-sm font-medium text-slate-700 dark:text-slate-300 mb-2">
              <Search size={14} className="text-primary-600" />
              Search Object Access
            </label>
            <input
              type="text"
              placeholder="DB.SCH.TABLE"
              value={objectSearch}
              onChange={(e) => setObjectSearch(e.target.value)}
              className="w-full px-3 py-2 border border-slate-300 dark:border-slate-600 rounded-lg bg-white dark:bg-slate-800 text-slate-900 dark:text-white"
            />
          </div>

          {/* User Search */}
          <div>
            <label className="flex items-center gap-2 text-sm font-medium text-slate-700 dark:text-slate-300 mb-2">
              <Users size={14} className="text-primary-600" />
              Path for User
            </label>
            <input
              type="text"
              placeholder="Search users..."
              value={userSearch}
              onChange={(e) => setUserSearch(e.target.value)}
              className="w-full px-3 py-2 border border-slate-300 dark:border-slate-600 rounded-lg bg-white dark:bg-slate-800 text-slate-900 dark:text-white"
            />
          </div>

          <label className="flex items-center gap-2 self-end pb-2 text-sm font-medium text-slate-700 dark:text-slate-300">
            <input
              type="checkbox"
              checked={lineageOnly}
              onChange={(event) => setLineageOnly(event.target.checked)}
              disabled={!selectedRole}
              className="h-4 w-4"
            />
            Lineage only
          </label>
          <label className="flex items-center gap-2 self-end pb-2 text-sm font-medium text-slate-700 dark:text-slate-300">
            <input
              type="checkbox"
              checked={simplifyLinks}
              onChange={(event) => setSimplifyLinks(event.target.checked)}
              className="h-4 w-4"
            />
            Simplify redundant links
          </label>
          <label className="flex items-center gap-2 self-end pb-2 text-sm font-medium text-slate-700 dark:text-slate-300">
            <input
              type="checkbox"
              checked={temporaryGrantOverlay}
              onChange={(event) => setTemporaryGrantOverlay(event.target.checked)}
              className="h-4 w-4"
            />
            Temporary grants
          </label>
          <label className="flex items-center gap-2 self-end pb-2 text-sm font-medium text-slate-700 dark:text-slate-300">
            <input
              type="checkbox"
              checked={driftOverlay}
              onChange={(event) => setDriftOverlay(event.target.checked)}
              className="h-4 w-4"
            />
            Drift findings
          </label>
          {isLargeHierarchy && (
            <label className="flex items-center gap-2 self-end pb-2 text-sm font-medium text-slate-700 dark:text-slate-300">
              <input
                type="checkbox"
                checked={showAllBranches}
                onChange={(event) => setShowAllBranches(event.target.checked)}
                className="h-4 w-4"
              />
              Show all branches
            </label>
          )}
        </div>
      </div>

      {isLargeHierarchy && !showAllBranches && !lineageOnly && (
        <div className="border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-900 dark:border-sky-900/60 dark:bg-sky-950/20 dark:text-sky-100 rounded-lg">
          Showing hierarchy through level {COLLAPSE_DEPTH + 1} of {allRoles.length} roles. Use a role search, lineage isolation, or “Show all branches” to inspect deeper paths.
        </div>
      )}

      {/* Main Content */}
      <div className="grid grid-cols-1 lg:grid-cols-4 gap-4">
        {/* Diagram */}
        <div className="lg:col-span-3 card p-0 overflow-hidden" style={{ height: '600px' }}>
          {nodes.length > 0 ? (
            <ReactFlow
              nodes={nodes}
              edges={edges}
              nodeTypes={nodeTypes}
              fitView
            >
              <Background />
              <Controls />
              <MiniMap />
            </ReactFlow>
          ) : (
            <div className="flex items-center justify-center h-full">
              <p className="text-slate-500">No roles found</p>
            </div>
          )}
        </div>

        {/* Action Panel */}
        <div className="card flex flex-col">
          <h3 className="text-lg font-semibold text-slate-900 dark:text-white mb-4 flex items-center gap-2">
            <Zap size={18} className="text-amber-500" />
            Active Node Control
          </h3>

          {!selectedRole ? (
            <div className="flex-1 flex items-center justify-center text-center">
              <div className="flex flex-col items-center gap-2">
                <Lightbulb size={24} className="text-amber-500 mb-2" />
                <p className="text-sm text-slate-500 dark:text-slate-400 font-medium">
                  Click on a node inside the tree canvas to open actions.
                </p>
              </div>
            </div>
          ) : (
            <div className="space-y-3 flex-1">
              <div className="p-3 bg-green-50 dark:bg-green-900/20 rounded-lg">
                <p className="text-sm font-medium text-green-900 dark:text-green-300">
                  Selected: <code className="font-mono">{selectedRole}</code>
                </p>
              </div>

              {selectedRoleNode?.is_app_managed && (
                <div className="rounded-lg border border-slate-200 p-3 text-sm dark:border-slate-700">
                  {isLoadingRoleDetails ? (
                    <div className="flex items-center gap-2 text-slate-500"><Loader size={16} className="animate-spin" />Loading role summary...</div>
                  ) : roleDetails ? (
                    <div className="space-y-2 text-slate-700 dark:text-slate-300">
                      <div className="flex justify-between gap-3"><span>Direct users</span><strong>{roleDetails.active_users_count}</strong></div>
                      <div className="flex justify-between gap-3"><span>Status</span><strong>{roleDetails.compliance_status}</strong></div>
                      <div><span className="text-slate-500">Parents:</span> {roleDetails.parent_roles.join(', ') || 'None'}</div>
                      <div><span className="text-slate-500">Children:</span> {roleDetails.child_roles.join(', ') || 'None'}</div>
                      {roleDetails.has_expiring_grants && <div className="text-amber-600 dark:text-amber-300">Contains expiring grants</div>}
                    </div>
                  ) : null}
                </div>
              )}

              <div className="space-y-2">
                <button
                  onClick={() => setActiveAction('grants')}
                  className="w-full flex items-center justify-center gap-2 px-3 py-2 bg-slate-200 dark:bg-slate-700 hover:bg-slate-300 dark:hover:bg-slate-600 rounded-lg text-sm font-medium text-slate-900 dark:text-white transition-colors"
                >
                  <Settings size={16} className="text-primary-600" />
                  Mutate Grants
                </button>

                <button
                  onClick={() => setActiveAction('assign')}
                  className="w-full flex items-center justify-center gap-2 px-3 py-2 bg-slate-200 dark:bg-slate-700 hover:bg-slate-300 dark:hover:bg-slate-600 rounded-lg text-sm font-medium text-slate-900 dark:text-white transition-colors"
                >
                  <Users size={16} className="text-primary-600" />
                  Assign Users
                </button>

                <button
                  onClick={() => setActiveAction('add-child')}
                  className="w-full flex items-center justify-center gap-2 px-3 py-2 bg-slate-200 dark:bg-slate-700 hover:bg-slate-300 dark:hover:bg-slate-600 rounded-lg text-sm font-medium text-slate-900 dark:text-white transition-colors"
                >
                  <GitBranch size={16} className="text-primary-600" />
                  Add Child
                </button>

                <button
                  onClick={() => {
                    onNavigateToTab?.('reconciliation', { focusRole: selectedRole })
                  }}
                  className="w-full flex items-center justify-center gap-2 px-3 py-2 bg-slate-200 dark:bg-slate-700 hover:bg-slate-300 dark:hover:bg-slate-600 rounded-lg text-sm font-medium text-slate-900 dark:text-white transition-colors"
                >
                  <Eye size={16} className="text-primary-600" />
                  View Drift
                </button>

                <button
                  onClick={() => setDetailsOpen(true)}
                  className="w-full flex items-center justify-center gap-2 px-3 py-2 bg-slate-200 dark:bg-slate-700 hover:bg-slate-300 dark:hover:bg-slate-600 rounded-lg text-sm font-medium text-slate-900 dark:text-white transition-colors"
                >
                  <Eye size={16} className="text-primary-600" />
                  Inspect Grants
                </button>

                <button
                  onClick={() => setReviewRole(selectedRole)}
                  className="w-full flex items-center justify-center gap-2 px-3 py-2 bg-slate-200 dark:bg-slate-700 hover:bg-slate-300 dark:hover:bg-slate-600 rounded-lg text-sm font-medium text-slate-900 dark:text-white transition-colors"
                >
                  <Shield size={16} className="text-primary-600" />
                  {selectedRoleNode?.is_app_managed ? 'Review Role' : 'Review & Add to Control Table'}
                </button>

                <button
                  onClick={() => setActiveAction('clone')}
                  className="w-full flex items-center justify-center gap-2 px-3 py-2 bg-slate-200 dark:bg-slate-700 hover:bg-slate-300 dark:hover:bg-slate-600 rounded-lg text-sm font-medium text-slate-900 dark:text-white transition-colors"
                >
                  <Copy size={16} className="text-primary-600" />
                  Clone Structure
                </button>

                <button
                  onClick={() => {
                    setSelectedRole(null)
                    setActiveAction(null)
                  }}
                  className="w-full flex items-center justify-center gap-2 px-3 py-2 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 rounded-lg text-sm font-medium text-slate-900 dark:text-white transition-colors"
                >
                  <X size={16} className="text-primary-600" />
                  Deselect Node
                </button>

                {selectedRoleNode?.is_app_managed && (
                  <button
                    onClick={() => {
                      if (window.confirm(`Archive ${selectedRole}? The Snowflake role will not be dropped.`)) {
                        archiveRole.mutate(selectedRole)
                      }
                    }}
                    disabled={archiveRole.isPending}
                    className="w-full flex items-center justify-center gap-2 px-3 py-2 bg-amber-100 dark:bg-amber-900/30 hover:bg-amber-200 dark:hover:bg-amber-900/50 rounded-lg text-sm font-medium text-amber-900 dark:text-amber-200 transition-colors disabled:opacity-60"
                  >
                    <Shield size={16} />
                    {archiveRole.isPending ? 'Archiving...' : 'Archive Managed Role'}
                  </button>
                )}
              </div>
            </div>
          )}

          {/* Legend */}
          <div className="mt-4 pt-4 border-t border-slate-200 dark:border-slate-700 space-y-2 text-sm">
            <div className="flex items-center gap-2">
              <div className="w-4 h-4 rounded" style={{ backgroundColor: '#8b5cf6' }}></div>
              <span className="text-slate-600 dark:text-slate-400">System Roles</span>
            </div>
            <div className="flex items-center gap-2">
              <div className="w-4 h-4 rounded" style={{ backgroundColor: '#3b82f6' }}></div>
              <span className="text-slate-600 dark:text-slate-400">App-Managed Roles</span>
            </div>
            <div className="flex items-center gap-2">
              <div className="w-4 h-4 rounded" style={{ backgroundColor: '#ef4444' }}></div>
              <span className="text-slate-600 dark:text-slate-400">Drift Detected</span>
            </div>
          </div>
        </div>
      </div>

      <RoleReviewModal roleName={reviewRole} onClose={() => setReviewRole(null)} />

      <RoleDetailsModal
        isOpen={detailsOpen}
        roleName={selectedRole}
        onClose={() => setDetailsOpen(false)}
      />

      <Modal
        isOpen={activeAction === 'grants'}
        onClose={() => setActiveAction(null)}
        title={`Mutate Grants: ${selectedRole ?? ''}`}
        icon={<Settings size={20} className="text-primary-600" />}
        maxWidth="2xl"
      >
        <PrivilegeManager selectedRole={selectedRole ?? undefined} />
      </Modal>

      <Modal
        isOpen={activeAction === 'assign'}
        onClose={() => setActiveAction(null)}
        title={`Assign Users: ${selectedRole ?? ''}`}
        icon={<Users size={20} className="text-primary-600" />}
        maxWidth="lg"
      >
        <GrantRoleForm defaultRoleName={selectedRole ?? undefined} />
      </Modal>

      <Modal
        isOpen={activeAction === 'add-child'}
        onClose={() => setActiveAction(null)}
        title={`Add Child Role under ${selectedRole ?? ''}`}
        icon={<GitBranch size={20} className="text-primary-600" />}
        maxWidth="lg"
      >
        <CreateManagedRoleForm parentRole={selectedRole ?? undefined} />
      </Modal>

      <Modal
        isOpen={activeAction === 'clone'}
        onClose={() => setActiveAction(null)}
        title={`Clone Structure from ${selectedRole ?? ''}`}
        icon={<Copy size={20} className="text-primary-600" />}
        maxWidth="lg"
      >
        <CreateManagedRoleForm cloneSource={selectedRole ?? undefined} />
      </Modal>

      {/* Statistics */}
      <div className="grid grid-cols-4 gap-4">
        <div className="card">
          <div className="text-sm text-slate-600 dark:text-slate-400">Total Roles</div>
          <div className="text-2xl font-bold text-slate-900 dark:text-white mt-1">{allRoles.length}</div>
        </div>
        <div className="card">
          <div className="text-sm text-slate-600 dark:text-slate-400">System Roles</div>
          <div className="text-2xl font-bold text-slate-900 dark:text-white mt-1">
            {allRoles.filter(r => SYSTEM_ROLES.has(r.role_name.toUpperCase())).length}
          </div>
        </div>
        <div className="card">
          <div className="text-sm text-slate-600 dark:text-slate-400">App-Managed</div>
          <div className="text-2xl font-bold text-slate-900 dark:text-white mt-1">
            {allRoles.filter(r => r.is_app_managed).length}
          </div>
        </div>
        <div className="card">
          <div className="text-sm text-slate-600 dark:text-slate-400">Drift Items</div>
          <div className="text-2xl font-bold text-slate-900 dark:text-white mt-1">
            {allRoles.filter(r => !SYSTEM_ROLES.has(r.role_name.toUpperCase()) && !r.is_app_managed).length}
          </div>
        </div>
      </div>

    </div>
  )
}

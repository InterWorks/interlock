import { useEffect, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { AlertCircle, CheckCircle, Loader, Smartphone as Load } from 'lucide-react'
import { toast } from 'react-hot-toast'
import { Button } from '@/components/ui/Button'
import PrivilegeMatrix from './PrivilegeMatrix'
import { Card } from '@/components/ui/Card'
import { useServices } from '@/contexts/ServiceContext'
import { useRoles } from '@/hooks/useRBAC'
import { rbacQueryKeys } from '@/api/query-keys/rbac'
import type { PrivilegeGrant, PrivilegeMutation } from '@/types/rbac'

const OBJECT_TYPES = ['DATABASE', 'SCHEMA', 'TABLE', 'VIEW', 'WAREHOUSE', 'FUNCTION', 'PROCEDURE', 'STAGE', 'PIPE', 'STREAM', 'TASK']

interface PrivilegeManagerProps {
  selectedRole?: string
}

export function PrivilegeManager({ selectedRole }: PrivilegeManagerProps) {
  const { rbacService } = useServices()
  const queryClient = useQueryClient()
  const { data: roles = [] } = useRoles()
  const [selectedPrivileges, setSelectedPrivileges] = useState<string[]>([])
  const [privilegesRoleName, setPrivilegesRoleName] = useState('')
  const [objectType, setObjectType] = useState('SCHEMA')
  const [objectName, setObjectName] = useState('')
  const [currentGrants, setCurrentGrants] = useState<PrivilegeGrant[]>([])
  const [loading, setLoading] = useState(false)
  const [deploying, setDeploying] = useState(false)
  const [staging, setStaging] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (selectedRole) {
      setPrivilegesRoleName(selectedRole)
    }
  }, [selectedRole])

  // Show what the role holds as soon as it is chosen, instead of waiting for "Load Profile".
  useEffect(() => {
    if (!privilegesRoleName) {
      setCurrentGrants([])
      return
    }
    let cancelled = false
    rbacService
      .getRoleGrants(privilegesRoleName)
      .then((result) => {
        if (!cancelled) setCurrentGrants(result.grants)
      })
      .catch((requestError: unknown) => {
        if (!cancelled) setError(requestError instanceof Error ? requestError.message : 'Unable to load role grants.')
      })
    return () => {
      cancelled = true
    }
  }, [privilegesRoleName, rbacService])

  // Picking an object (or changing the role) selects what is already granted on it.
  const chooseObject = (type: string, name: string) => {
    setObjectType(type)
    setObjectName(name)
    setSelectedPrivileges(
      currentGrants
        .filter((grant) => grant.object_type.toUpperCase() === type && (grant.object_name || '').toUpperCase() === name.toUpperCase())
        .map((grant) => grant.privilege),
    )
  }

  const scopedGrants = currentGrants.filter((grant) =>
    grant.object_type.toUpperCase() === objectType &&
    (grant.object_name || '').toUpperCase() === objectName.trim().toUpperCase(),
  )
  const existingPrivileges = scopedGrants.map((grant) => grant.privilege)
  const additions = selectedPrivileges.filter((privilege) => !existingPrivileges.includes(privilege))
  const removals = existingPrivileges.filter((privilege) => !selectedPrivileges.includes(privilege))

  const handleLoadExisting = async () => {
    if (!privilegesRoleName) return
    setLoading(true)
    setError(null)
    try {
      const grants = await rbacService.getRoleGrants(privilegesRoleName)
      setCurrentGrants(grants.grants)
      const selected = grants.grants
        .filter((grant) => grant.object_type.toUpperCase() === objectType && (grant.object_name || '').toUpperCase() === objectName.trim().toUpperCase())
        .map((grant) => grant.privilege)
      setSelectedPrivileges(selected)
      toast.success(`Loaded ${grants.grants.length} live grant${grants.grants.length === 1 ? '' : 's'}.`)
    } catch (requestError) {
      const message = requestError instanceof Error ? requestError.message : 'Unable to load role grants.'
      setError(message)
      toast.error(message)
    } finally {
      setLoading(false)
    }
  }

  const handleDeployment = async () => {
    if (!privilegesRoleName || !objectName.trim() || (additions.length === 0 && removals.length === 0)) return
    setDeploying(true)
    setError(null)
    const toMutation = (privilege: string): PrivilegeMutation => ({
      privilege,
      object_type: objectType,
      object_name: objectName.trim(),
    })

    try {
      const preview = await rbacService.previewRoleGrants(
        privilegesRoleName,
        objectType,
        objectName.trim(),
        selectedPrivileges,
      )
      const results = await Promise.all([
        preview.grants_to_add.length > 0 ? rbacService.addRoleGrants(privilegesRoleName, preview.grants_to_add.map(toMutation), 'Role Management') : undefined,
        preview.grants_to_revoke.length > 0 ? rbacService.revokeRoleGrants(privilegesRoleName, preview.grants_to_revoke.map(toMutation), 'Role Management') : undefined,
      ])
      const failed = results.filter(Boolean).reduce((count, result) => count + (result?.failed || 0), 0)
      if (failed > 0) {
        throw new Error(`${failed} privilege change${failed === 1 ? '' : 's'} could not be applied.`)
      }
      await handleLoadExisting()
      toast.success('Privilege changes applied.')
    } catch (requestError) {
      const message = requestError instanceof Error ? requestError.message : 'Unable to apply privilege changes.'
      setError(message)
      toast.error(message)
    } finally {
      setDeploying(false)
    }
  }

  const handleStageMutation = async () => {
    if (!privilegesRoleName || !objectName.trim() || (additions.length === 0 && removals.length === 0)) return
    setStaging(true)
    setError(null)
    try {
      const preview = await rbacService.previewRoleGrants(
        privilegesRoleName, objectType, objectName.trim(), selectedPrivileges,
      )
      const staged = await rbacService.stageMutation({
        role_name: privilegesRoleName,
        object_type: objectType,
        object_name: objectName.trim(),
        grants_to_add: preview.grants_to_add,
        grants_to_revoke: preview.grants_to_revoke,
      })
      queryClient.invalidateQueries({ queryKey: rbacQueryKeys.stagedMutations() })
      toast.success(`Mutation ${staged.request_id.slice(0, 8)} staged for approval.`)
    } catch (requestError) {
      const message = requestError instanceof Error ? requestError.message : 'Unable to stage mutation.'
      setError(message)
      toast.error(message)
    } finally {
      setStaging(false)
    }
  }

  return (
    <div className="space-y-6 animate-in fade-in slide-in-from-bottom-4 duration-500">
      <Card className="relative overflow-hidden">
        <div className="flex flex-col gap-4 mb-6">
          <div>
            <h3 className="text-xl font-black text-slate-900 dark:text-white">Access Orchestrator</h3>
            <p className="text-xs text-slate-500 font-bold uppercase tracking-widest mt-1">
              Object-Level Privilege Management
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <div className="relative group">
              <select
                value={privilegesRoleName}
                onChange={(e) => setPrivilegesRoleName(e.target.value)}
                className="pl-4 pr-10 py-2.5 bg-slate-50 dark:bg-slate-900/50 border border-slate-200 dark:border-slate-800 rounded-xl focus:ring-2 focus:ring-primary-500 outline-none uppercase font-mono text-sm w-full sm:w-56 transition-all group-hover:border-slate-300 dark:group-hover:border-slate-700"
              >
                <option value="">SELECT ROLE...</option>
                {privilegesRoleName && !roles.some((role) => role.name === privilegesRoleName) && (
                  <option value={privilegesRoleName}>{privilegesRoleName}</option>
                )}
                {roles.filter((role) => role.isEnabled).map((role) => <option key={role.id} value={role.name}>{role.name}</option>)}
              </select>
            </div>
            <select
              value={objectType}
              onChange={(event) => setObjectType(event.target.value)}
              className="px-3 py-2.5 bg-slate-50 dark:bg-slate-900/50 border border-slate-200 dark:border-slate-800 rounded-xl font-mono text-sm"
            >
              {OBJECT_TYPES.map((type) => <option key={type} value={type}>{type}</option>)}
            </select>
            <input
              type="text"
              value={objectName}
              onChange={(event) => setObjectName(event.target.value.toUpperCase())}
              placeholder="OBJECT NAME..."
              className="px-4 py-2.5 bg-slate-50 dark:bg-slate-900/50 border border-slate-200 dark:border-slate-800 rounded-xl font-mono text-sm w-full sm:w-56"
            />
            <Button
              variant="outline"
              size="sm"
              onClick={handleLoadExisting}
              disabled={!privilegesRoleName || loading}
              className="font-bold uppercase tracking-tighter"
            >
              {loading ? <Loader className="animate-spin" size={16} /> : <Load size={16} />}
              <span className="ml-2">Load Profile</span>
            </Button>
          </div>
        </div>

        {privilegesRoleName && (
          <div className="mb-6" data-testid="current-grants">
            <div className="mb-2 text-[10px] font-black uppercase tracking-widest text-slate-400">
              Current grants ({currentGrants.length}). Select one to edit it.
            </div>
            {currentGrants.length === 0 ? (
              <p className="text-sm text-slate-500">This role has no privilege grants yet.</p>
            ) : (
              <div className="max-h-48 overflow-auto rounded-lg border border-slate-200 dark:border-slate-700">
                <table className="w-full text-left text-xs">
                  <thead className="sticky top-0 bg-slate-100 dark:bg-slate-800">
                    <tr>
                      <th className="px-3 py-1.5">Privilege</th>
                      <th className="px-3 py-1.5">Type</th>
                      <th className="px-3 py-1.5">Object</th>
                    </tr>
                  </thead>
                  <tbody>
                    {currentGrants.map((grant, index) => (
                      <tr
                        key={`${grant.privilege}-${grant.object_type}-${grant.object_name}-${index}`}
                        onClick={() => chooseObject(grant.object_type.toUpperCase(), grant.object_name || '')}
                        className="cursor-pointer border-t border-slate-100 hover:bg-primary-50 dark:border-slate-800 dark:hover:bg-slate-800"
                      >
                        <td className="px-3 py-1.5 font-mono">{grant.privilege}</td>
                        <td className="px-3 py-1.5">{grant.object_type}</td>
                        <td className="px-3 py-1.5 font-mono">{grant.object_name}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        <PrivilegeMatrix
          selectedPrivileges={selectedPrivileges}
          onPrivilegesChange={setSelectedPrivileges}
          grantedPrivileges={existingPrivileges}
          objectType={objectType}
        />

        <div className="flex items-center justify-between pt-4 border-t border-slate-100 dark:border-slate-800 mt-4">
          <div className="flex items-center gap-4">
            <div className="flex flex-col">
              <span className="text-[10px] font-black text-slate-400 uppercase tracking-widest">Selected Changes</span>
              <span className="text-lg font-black text-slate-900 dark:text-white">{selectedPrivileges.length}</span>
            </div>
          </div>

          <div className="flex gap-3">
            <Button
              variant="ghost"
              onClick={() => setSelectedPrivileges([])}
              className="text-slate-500 hover:text-slate-900 font-bold uppercase text-xs"
            >
              Discard Changes
            </Button>
            <Button
              variant="outline"
              onClick={handleStageMutation}
              isLoading={staging}
              disabled={!privilegesRoleName || !objectName.trim() || (additions.length === 0 && removals.length === 0) || staging}
              className="font-bold uppercase text-xs"
            >
              {staging ? 'Staging...' : 'Stage for Approval'}
            </Button>
            <Button
              onClick={handleDeployment}
              isLoading={deploying}
              disabled={!privilegesRoleName || !objectName.trim() || (additions.length === 0 && removals.length === 0) || deploying}
              className="px-8 shadow-lg shadow-primary-500/20"
            >
              {deploying ? 'Applying...' : 'Apply Changes'}
            </Button>
          </div>
        </div>

        {(additions.length > 0 || removals.length > 0) && (
          <div className="mt-6 grid gap-3 md:grid-cols-2">
            <div className="border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900 dark:border-emerald-800 dark:bg-emerald-900/20 dark:text-emerald-100 rounded-lg">
              <strong>Grant</strong>: {additions.length ? additions.join(', ') : 'No additions'}
            </div>
            <div className="border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-900/20 dark:text-amber-100 rounded-lg">
              <strong>Revoke</strong>: {removals.length ? removals.join(', ') : 'No removals'}
            </div>
          </div>
        )}

        {error && (
          <div className="mt-6 flex items-center gap-3 rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800 dark:border-rose-800 dark:bg-rose-900/20 dark:text-rose-100">
            <AlertCircle size={18} />
            {error}
          </div>
        )}

        {!error && currentGrants.length > 0 && additions.length === 0 && removals.length === 0 && (
          <div className="mt-6 flex items-center gap-3 rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800 dark:border-emerald-800 dark:bg-emerald-900/20 dark:text-emerald-100">
            <CheckCircle size={18} />
            The selected privileges match the live grants for this object.
          </div>
        )}
      </Card>
    </div>
  )
}

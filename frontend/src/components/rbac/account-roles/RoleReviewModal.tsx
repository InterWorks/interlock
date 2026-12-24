import { useState } from 'react'
import { CheckCircle, Loader, ShieldCheck } from 'lucide-react'
import { Modal } from '@/components/ui/Modal'
import { Button } from '@/components/ui/Button'
import { useAdoptRole, useRoleReview } from '@/hooks/useRBAC'
import { describeApiError } from '@/utils/apiError'

interface RoleReviewModalProps {
  roleName: string | null
  onClose: () => void
}

function NameList({ title, names, empty }: { title: string; names: string[]; empty: string }) {
  return (
    <div>
      <div className="mb-1 text-[10px] font-bold uppercase tracking-widest text-slate-400">
        {title} ({names.length})
      </div>
      {names.length === 0 ? (
        <p className="text-sm text-slate-500">{empty}</p>
      ) : (
        <ul className="flex flex-wrap gap-1.5">
          {names.map((name) => (
            <li
              key={name}
              className="rounded bg-slate-100 px-2 py-0.5 font-mono text-xs dark:bg-slate-800"
            >
              {name}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

/**
 * Shows an account role's live parents, children, grants and users, and lets an admin add it
 * to the control table if it should exist. Adopting only records the role: nothing changes in
 * the account.
 */
export function RoleReviewModal({ roleName, onClose }: RoleReviewModalProps) {
  const { data: review, isLoading, error } = useRoleReview(roleName)
  const adopt = useAdoptRole()
  const [owner, setOwner] = useState('')
  const [importUsers, setImportUsers] = useState(true)

  const close = () => {
    adopt.reset()
    setOwner('')
    setImportUsers(true)
    onClose()
  }

  const submit = () => {
    if (!roleName) return
    adopt.mutate({
      roleName,
      request: { business_owner: owner.trim() || null, import_user_bindings: importUsers },
    })
  }

  const adopted = adopt.data
  const canAdopt = !!review && !review.in_control_table && !review.is_protected && !adopted

  return (
    <Modal
      isOpen={!!roleName}
      onClose={close}
      title={`Review role: ${roleName ?? ''}`}
      maxWidth="2xl"
      icon={<ShieldCheck size={18} />}
      footer={
        <>
          <Button variant="ghost" onClick={close}>
            {adopted ? 'Close' : 'Cancel'}
          </Button>
          {canAdopt && (
            <Button onClick={submit} isLoading={adopt.isPending}>
              Add to control table
            </Button>
          )}
        </>
      }
    >
      {isLoading && (
        <div className="flex items-center gap-2 py-8 text-sm text-slate-500">
          <Loader className="animate-spin" size={16} /> Reading the role from the account...
        </div>
      )}

      {error && (
        <p role="alert" className="text-sm text-rose-600">
          Could not read this role: {describeApiError(error)}
        </p>
      )}

      {review && (
        <div className="space-y-5">
          {adopted ? (
            <div
              role="status"
              className="flex items-start gap-2 rounded-lg border border-emerald-300 bg-emerald-50 p-3 text-sm text-emerald-900 dark:border-emerald-700 dark:bg-emerald-900/20 dark:text-emerald-200"
            >
              <CheckCircle size={16} className="mt-0.5 shrink-0" />
              <span>
                {adopted.role_name} is now in the control table
                {adopted.parent_role ? `, under ${adopted.parent_role}` : ''}.{' '}
                {adopted.bindings_imported} user assignment{adopted.bindings_imported === 1 ? '' : 's'} recorded.
                Nothing was changed in the account.
              </span>
            </div>
          ) : review.in_control_table ? (
            <p className="rounded-lg border border-slate-200 p-3 text-sm dark:border-slate-700">
              This role is already in the control table
              {review.business_owner ? `, owned by ${review.business_owner}` : ''}.
            </p>
          ) : review.is_protected ? (
            <p className="rounded-lg border border-slate-200 p-3 text-sm dark:border-slate-700">
              This is a system role, so it is never added to the control table.
            </p>
          ) : (
            <p className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-900/20 dark:text-amber-200">
              This role exists in the account but not in the control table. Review what it can do
              and who has it, then add it if it should exist.
            </p>
          )}

          <div className="grid gap-4 md:grid-cols-2">
            <NameList title="Parent roles" names={review.parent_roles} empty="No parent roles." />
            <NameList title="Child roles" names={review.child_roles} empty="No child roles." />
          </div>

          <NameList title="Users with this role" names={review.users} empty="No users have this role directly." />

          <div>
            <div className="mb-1 text-[10px] font-bold uppercase tracking-widest text-slate-400">
              Privileges granted ({review.grants.length})
            </div>
            {review.grants.length === 0 ? (
              <p className="text-sm text-slate-500">No privileges are granted to this role.</p>
            ) : (
              <div className="max-h-56 overflow-auto rounded border border-slate-200 dark:border-slate-700">
                <table className="w-full text-left text-xs">
                  <thead className="sticky top-0 bg-slate-100 dark:bg-slate-800">
                    <tr>
                      <th className="px-3 py-1.5">Privilege</th>
                      <th className="px-3 py-1.5">On</th>
                      <th className="px-3 py-1.5">Object</th>
                      <th className="px-3 py-1.5">Grant option</th>
                    </tr>
                  </thead>
                  <tbody>
                    {review.grants.map((grant, index) => (
                      <tr
                        key={`${grant.privilege}-${grant.object_type}-${grant.object_name}-${index}`}
                        className="border-t border-slate-100 dark:border-slate-800"
                      >
                        <td className="px-3 py-1.5 font-mono">{grant.privilege}</td>
                        <td className="px-3 py-1.5">{grant.object_type}</td>
                        <td className="px-3 py-1.5 font-mono">{grant.object_name ?? ''}</td>
                        <td className="px-3 py-1.5">{grant.with_grant_option ? 'Yes' : 'No'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {canAdopt && (
            <div className="space-y-3 rounded-lg border border-slate-200 p-4 dark:border-slate-700">
              <div className="text-sm font-semibold">Add to control table</div>
              <label className="block text-sm">
                <span className="mb-1 block text-slate-600 dark:text-slate-300">
                  Business owner (optional)
                </span>
                <input
                  type="text"
                  value={owner}
                  onChange={(event) => setOwner(event.target.value)}
                  placeholder="owner@company.com"
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-900 dark:border-slate-600 dark:bg-slate-800 dark:text-white"
                />
              </label>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={importUsers}
                  onChange={(event) => setImportUsers(event.target.checked)}
                />
                Also record the {review.users.length} current user assignment
                {review.users.length === 1 ? '' : 's'}
              </label>
              <p className="text-xs text-slate-500">
                This only records the role in InterLock. Nothing is created, granted or revoked in
                the account.
              </p>
              {adopt.isError && (
                <p role="alert" className="text-sm text-rose-600">
                  {describeApiError(adopt.error)}
                </p>
              )}
            </div>
          )}
        </div>
      )}
    </Modal>
  )
}

import { useState } from 'react'
import { useReconciliationDrift, useRemediateDrift } from '@/hooks/useRBAC'
import {
  Loader,
  AlertCircle,
  CheckCircle,
} from 'lucide-react'
import type { DriftItem } from '@/types/rbac'
import { Button } from '@/components/ui/Button'
import { DriftItemCard } from './DriftItemCard'
import { RoleReviewModal } from '../account-roles/RoleReviewModal'
import { useProviderName } from '@/hooks/useProvider'

export default function DriftRemediationActions() {
  const providerName = useProviderName()
  const [selectedItems, setSelectedItems] = useState<Set<string>>(new Set())
  const [expandedItems, setExpandedItems] = useState<Set<string>>(new Set())
  const [reviewRole, setReviewRole] = useState<string | null>(null)

  const { data: driftData, isLoading, isError } = useReconciliationDrift()
  const remediateDrift = useRemediateDrift()

  const drift: DriftItem[] | undefined = driftData?.drift_items

  const toggleItemSelection = (itemId: string) => {
    const newSelected = new Set(selectedItems)
    if (newSelected.has(itemId)) {
      newSelected.delete(itemId)
    } else {
      newSelected.add(itemId)
    }
    setSelectedItems(newSelected)
  }

  const toggleExpanded = (itemId: string) => {
    const newExpanded = new Set(expandedItems)
    if (newExpanded.has(itemId)) {
      newExpanded.delete(itemId)
    } else {
      newExpanded.add(itemId)
    }
    setExpandedItems(newExpanded)
  }

  const handleSelectAll = () => {
    if (selectedItems.size === drift?.length) {
      setSelectedItems(new Set())
    } else {
      setSelectedItems(new Set(drift?.map((d) => d.id) || []))
    }
  }

  const handleRemediate = async () => {
    if (selectedItems.size === 0) {
      alert('Please select items to remediate')
      return
    }

    try {
      const itemsToRemediate = drift
        ?.filter((d) => selectedItems.has(d.id))
        .map((item) => ({
          id: item.id,
          type: item.type,
          action: item.remediation_action,
        })) || []

      await remediateDrift.mutateAsync({ items: itemsToRemediate })
      setSelectedItems(new Set())
    } catch (error: unknown) {
      console.error('Remediation error:', error)
    }
  }

  if (isLoading) {
    return (
      <div className="flex items-center justify-center h-96 card">
        <Loader className="animate-spin mr-2 text-primary-600" size={32} />
        <p className="text-slate-600 dark:text-slate-400">Scanning for infrastructure drift...</p>
      </div>
    )
  }

  if (isError) {
    return (
      <div className="flex items-start space-x-2 p-4 bg-red-100 dark:bg-red-900/20 text-red-700 dark:text-red-300 rounded-lg card border border-red-200">
        <AlertCircle size={20} className="flex-shrink-0 mt-0.5" />
        <span>Failed to load reconciliation drift data.</span>
      </div>
    )
  }

  if (!drift || drift.length === 0) {
    return (
      <div className="p-12 text-center card">
        <div className="w-16 h-16 bg-green-100 dark:bg-green-900/20 rounded-full flex items-center justify-center mx-auto mb-4">
          <CheckCircle size={32} className="text-green-600" />
        </div>
        <h3 className="text-xl font-semibold">Infrastructure In Sync</h3>
        <p className="text-slate-600 dark:text-slate-400 mt-2 max-w-sm mx-auto">
          {`No deviations detected between ${providerName} and your RBAC metadata.`}
        </p>
      </div>
    )
  }

  const criticalCount = drift.filter((d) => d.severity === 'critical').length
  const highCount = drift.filter((d) => d.severity === 'high').length

  return (
    <div className="space-y-6">
      {/* Header & Summary */}
      <div className="card shadow-sm border border-slate-200 dark:border-slate-800">
        <div className="flex items-center justify-between mb-6">
          <div>
            <h3 className="text-lg font-bold">Reconciliation Action Center</h3>
            <p className="text-sm text-slate-500">Resolve security and structural drift</p>
          </div>
          <div className="text-sm font-medium px-3 py-1 bg-slate-100 dark:bg-slate-800 rounded-full">
            {selectedItems.size} of {drift.length} items selected
          </div>
        </div>

        {/* Summary Stats */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-8">
          <div className="p-4 bg-slate-50/50 dark:bg-slate-900/30 rounded-xl border border-slate-100 dark:border-slate-800">
            <div className="text-[10px] font-bold text-slate-400 uppercase tracking-widest">Total Drift</div>
            <div className="text-2xl font-black mt-1">{drift.length}</div>
          </div>
          <div className="p-4 bg-red-50/30 dark:bg-red-900/10 rounded-xl border border-red-100/50 dark:border-red-900/20">
            <div className="text-[10px] font-bold text-red-400 uppercase tracking-widest">Critical</div>
            <div className="text-2xl font-black mt-1 text-red-600">{criticalCount}</div>
          </div>
          <div className="p-4 bg-orange-50/30 dark:bg-orange-900/10 rounded-xl border border-orange-100/50 dark:border-orange-900/20">
            <div className="text-[10px] font-bold text-orange-400 uppercase tracking-widest">High Severity</div>
            <div className="text-2xl font-black mt-1 text-orange-600">{highCount}</div>
          </div>
          <div className="p-4 bg-primary-50/30 dark:bg-primary-900/10 rounded-xl border border-primary-100/50 dark:border-primary-900/20">
            <div className="text-[10px] font-bold text-primary-400 uppercase tracking-widest">Selected</div>
            <div className="text-2xl font-black mt-1 text-primary-600">{selectedItems.size}</div>
          </div>
        </div>

        {/* Action Buttons */}
        <div className="flex items-center space-x-3 pt-4 border-t border-slate-100 dark:border-slate-800">
          <Button
            variant="ghost"
            size="sm"
            onClick={handleSelectAll}
            className="text-xs"
          >
            {selectedItems.size === drift.length ? 'Deselect All' : 'Select All'}
          </Button>
          <Button
            variant="primary"
            size="sm"
            onClick={handleRemediate}
            disabled={selectedItems.size === 0}
            isLoading={remediateDrift.isPending}
            className="text-xs px-6"
          >
            Remediate Selection
          </Button>
        </div>
      </div>

      {/* Drift Items List */}
      <div className="space-y-4">
        {drift.map((item) => (
          <DriftItemCard
            key={item.id}
            item={item}
            isSelected={selectedItems.has(item.id)}
            isExpanded={expandedItems.has(item.id)}
            onToggleSelection={toggleItemSelection}
            onToggleExpanded={toggleExpanded}
            onReview={setReviewRole}
          />
        ))}
      </div>

      <RoleReviewModal roleName={reviewRole} onClose={() => setReviewRole(null)} />
    </div>
  )
}

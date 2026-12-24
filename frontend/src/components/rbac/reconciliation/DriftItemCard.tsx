import { ChevronDown, ChevronUp } from 'lucide-react'
import type { DriftItem } from '@/types/rbac'
import { getSeverityColor, getSeverityIcon } from '@/utils/severity'

interface DriftItemCardProps {
  item: DriftItem
  isSelected: boolean
  isExpanded: boolean
  onToggleSelection: (id: string) => void
  onToggleExpanded: (id: string) => void
  onReview?: (roleName: string) => void
}

const EXTRA_ROLE_PREFIX = 'extra_role:'

export const DriftItemCard = ({
  item,
  isSelected,
  isExpanded,
  onToggleSelection,
  onToggleExpanded,
  onReview,
}: DriftItemCardProps) => {
  const reviewableRole =
    onReview && item.type === 'extra_role' && item.id.startsWith(EXTRA_ROLE_PREFIX)
      ? item.id.slice(EXTRA_ROLE_PREFIX.length)
      : null

  return (
    <div className="card border border-slate-200 dark:border-slate-700 overflow-hidden hover:shadow-md transition-shadow">
      {/* Item Header */}
      <div
        className="flex items-center space-x-4 p-4 cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-900/50"
        onClick={() => onToggleExpanded(item.id)}
      >
        <input
          type="checkbox"
          checked={isSelected}
          onChange={() => onToggleSelection(item.id)}
          onClick={(e) => e.stopPropagation()}
          className="w-5 h-5 rounded border-slate-300 text-primary-600 focus:ring-primary-500"
        />

        {getSeverityIcon(item.severity)}

        <div className="flex-1 min-w-0">
          <div className="font-medium truncate text-slate-900 dark:text-slate-100">{item.description}</div>
          <div className="mt-1 text-xs capitalize text-slate-500">
            Type: {item.type.replace(/_/g, ' ')}
          </div>
        </div>

        <span
          className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold tracking-wider ${getSeverityColor(
            item.severity
          )}`}
        >
          {item.severity.toUpperCase()}
        </span>

        {isExpanded ? (
          <ChevronUp size={20} className="text-slate-400" />
        ) : (
          <ChevronDown size={20} className="text-slate-400" />
        )}
      </div>

      {/* Item Details */}
      {isExpanded && (
        <div className="p-4 bg-slate-50 dark:bg-slate-900/50 border-t border-slate-200 dark:border-slate-700 space-y-4 animate-in slide-in-from-top-2 duration-200">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <div className="mb-1 text-[10px] font-bold uppercase tracking-widest text-slate-400">
                Current State
              </div>
              <code className="block overflow-x-auto rounded border border-slate-200 bg-white p-3 font-mono text-xs dark:border-slate-700 dark:bg-slate-800">
                {item.current_state}
              </code>
            </div>

            <div>
              <div className="mb-1 text-[10px] font-bold uppercase tracking-widest text-slate-400">
                Expected State
              </div>
              <code className="block overflow-x-auto rounded border border-slate-200 bg-white p-3 font-mono text-xs dark:border-slate-700 dark:bg-slate-800">
                {item.expected_state}
              </code>
            </div>
          </div>

          <div>
            <div className="text-[10px] font-bold text-blue-500/80 dark:text-blue-400 uppercase tracking-widest mb-1">
              Remediation Action
            </div>
            <div className="p-3 bg-blue-50 dark:bg-blue-900/20 rounded border border-blue-100 dark:border-blue-900/30 text-sm text-blue-700 dark:text-blue-300 font-medium">
              {item.remediation_action}
            </div>
            {reviewableRole && (
              <button
                type="button"
                onClick={() => onReview?.(reviewableRole)}
                className="mt-3 rounded-lg bg-primary-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-primary-700"
              >
                Review &amp; add to control table
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

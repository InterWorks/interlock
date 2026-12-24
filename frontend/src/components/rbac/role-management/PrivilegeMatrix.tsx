import { useState, useMemo } from 'react'
import { Search, ChevronDown, ChevronUp } from 'lucide-react'

interface PrivilegeCategory {
  name: string
  privileges: string[]
}

const PRIVILEGE_CATEGORIES: PrivilegeCategory[] = [
  {
    name: 'Database Privileges',
    privileges: [
      'CREATE SCHEMA',
      'MODIFY',
      'MONITOR',
      'USAGE',
      'EXECUTE TASK',
      'EXECUTE MANAGED TASK',
    ],
  },
  {
    name: 'Schema Privileges',
    privileges: [
      'CREATE TABLE',
      'CREATE VIEW',
      'CREATE STAGE',
      'CREATE PIPE',
      'CREATE PROCEDURE',
      'CREATE FUNCTION',
      'MODIFY',
      'MONITOR',
      'USAGE',
    ],
  },
  {
    name: 'Table/View Privileges',
    privileges: [
      'SELECT',
      'INSERT',
      'UPDATE',
      'DELETE',
      'TRUNCATE',
      'REFERENCES',
      'MONITOR',
      'MODIFY',
    ],
  },
  {
    name: 'Role Privileges',
    privileges: [
      'CREATE ROLE',
      'MANAGE GRANTS',
      'MONITOR',
      'OWNERSHIP',
    ],
  },
  {
    name: 'Warehouse Privileges',
    privileges: [
      'USAGE',
      'OPERATE',
      'MODIFY',
      'MONITOR',
      'OWNERSHIP',
    ],
  },
]

interface PrivilegeMatrixProps {
  selectedPrivileges: string[]
  onPrivilegesChange: (privileges: string[]) => void
  /** Privileges the role already holds on the chosen object; marked "Granted". */
  grantedPrivileges?: string[]
  /** When set, only the privilege group for that object type is listed. */
  objectType?: string
}

const CATEGORY_BY_OBJECT_TYPE: Record<string, string> = {
  DATABASE: 'Database Privileges',
  SCHEMA: 'Schema Privileges',
  TABLE: 'Table/View Privileges',
  VIEW: 'Table/View Privileges',
  WAREHOUSE: 'Warehouse Privileges',
  ROLE: 'Role Privileges',
}

export default function PrivilegeMatrix({
  selectedPrivileges,
  onPrivilegesChange,
  grantedPrivileges = [],
  objectType,
}: PrivilegeMatrixProps) {
  const [searchQuery, setSearchQuery] = useState('')
  const [expandedCategories, setExpandedCategories] = useState<Set<string>>(
    new Set(PRIVILEGE_CATEGORIES.map((c) => c.name))
  )

  const filteredCategories = useMemo(() => {
    const scoped = CATEGORY_BY_OBJECT_TYPE[(objectType ?? '').toUpperCase()]
    const categories = scoped
      ? PRIVILEGE_CATEGORIES.filter((category) => category.name === scoped)
      : PRIVILEGE_CATEGORIES
    if (!searchQuery.trim()) {
      return categories
    }

    const query = searchQuery.toLowerCase()
    return categories.map((category) => ({
      ...category,
      privileges: category.privileges.filter((p) =>
        p.toLowerCase().includes(query)
      ),
    })).filter((category) => category.privileges.length > 0)
  }, [searchQuery, objectType])

  const toggleCategory = (categoryName: string) => {
    const newExpanded = new Set(expandedCategories)
    if (newExpanded.has(categoryName)) {
      newExpanded.delete(categoryName)
    } else {
      newExpanded.add(categoryName)
    }
    setExpandedCategories(newExpanded)
  }

  const togglePrivilege = (privilege: string) => {
    if (selectedPrivileges.includes(privilege)) {
      onPrivilegesChange(
        selectedPrivileges.filter((p) => p !== privilege)
      )
    } else {
      onPrivilegesChange([...selectedPrivileges, privilege])
    }
  }

  const toggleCategory_Privileges = (categoryName: string) => {
    const categoryData = PRIVILEGE_CATEGORIES.find((c) => c.name === categoryName)
    if (!categoryData) return

    const categoryPrivileges = categoryData.privileges
    const allSelected = categoryPrivileges.every((p) =>
      selectedPrivileges.includes(p)
    )

    if (allSelected) {
      onPrivilegesChange(
        selectedPrivileges.filter((p) => !categoryPrivileges.includes(p))
      )
    } else {
      const newPrivileges = [...selectedPrivileges]
      categoryPrivileges.forEach((p) => {
        if (!newPrivileges.includes(p)) {
          newPrivileges.push(p)
        }
      })
      onPrivilegesChange(newPrivileges)
    }
  }

  const categoryStats = useMemo(() => {
    return PRIVILEGE_CATEGORIES.map((category) => {
      const selected = category.privileges.filter((p) =>
        selectedPrivileges.includes(p)
      ).length
      return {
        name: category.name,
        selected,
        total: category.privileges.length,
      }
    })
  }, [selectedPrivileges])

  return (
    <div className="space-y-3">
      {/* Search */}
      <div className="relative">
        <Search
          size={18}
          className="absolute left-3 top-1/2 transform -translate-y-1/2 text-slate-400"
        />
        <input
          type="text"
          placeholder="Search privileges..."
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          className="w-full pl-10 pr-4 py-1.5 text-sm border border-slate-300 dark:border-slate-600 rounded-lg bg-white dark:bg-slate-800"
        />
      </div>

      {/* Summary */}
      <div className="px-3 py-1.5 bg-blue-50 dark:bg-blue-900/20 text-blue-700 dark:text-blue-300 rounded-lg text-xs">
        <strong>{selectedPrivileges.length}</strong> privilege(s) selected
      </div>

      {/* Categories */}
      <div className="space-y-2">
        {filteredCategories.map((category) => {
          const stats = categoryStats.find((s) => s.name === category.name)
          const isExpanded = expandedCategories.has(category.name)
          const allSelected = category.privileges.every((p) =>
            selectedPrivileges.includes(p)
          )

          return (
            <div key={category.name} className="border border-slate-200 dark:border-slate-700 rounded-lg overflow-hidden">
              {/* Category Header */}
              <button
                onClick={() => toggleCategory(category.name)}
                className="w-full px-3 py-2 flex items-center justify-between bg-slate-50 dark:bg-slate-900/50 hover:bg-slate-100 dark:hover:bg-slate-900 transition-colors"
              >
                <div className="flex items-center space-x-3 flex-1">
                  {isExpanded ? (
                    <ChevronUp size={18} className="text-slate-600 dark:text-slate-400" />
                  ) : (
                    <ChevronDown size={18} className="text-slate-600 dark:text-slate-400" />
                  )}
                  <div className="text-left">
                    <div className="font-medium">{category.name}</div>
                    <div className="text-xs text-slate-600 dark:text-slate-400">
                      {stats?.selected || 0} of {stats?.total || 0} selected
                    </div>
                  </div>
                </div>

                {/* Select All Button */}
                <button
                  onClick={(e) => {
                    e.stopPropagation()
                    toggleCategory_Privileges(category.name)
                  }}
                  className={`px-3 py-1 rounded text-sm font-medium transition-colors ${
                    allSelected
                      ? 'bg-primary-600 text-white'
                      : 'bg-slate-200 dark:bg-slate-700 text-slate-700 dark:text-slate-300 hover:bg-slate-300 dark:hover:bg-slate-600'
                  }`}
                >
                  {allSelected ? 'All' : 'None'}
                </button>
              </button>

              {/* Privileges List */}
              {isExpanded && (
                <div className="p-3 bg-white dark:bg-slate-800 border-t border-slate-200 dark:border-slate-700">
                  {category.privileges.length === 0 && (
                    <div className="text-sm text-slate-500 text-center py-2">
                      No privileges match your search
                    </div>
                  )}
                  <div className="flex flex-wrap gap-2">
                    {category.privileges.map((privilege) => {
                      const isSelected = selectedPrivileges.includes(privilege)
                      const isGranted = grantedPrivileges.includes(privilege)
                      return (
                        <label
                          key={privilege}
                          className={`flex cursor-pointer items-center gap-2 rounded-md border px-2.5 py-1 text-xs transition-colors ${
                            isSelected
                              ? 'border-primary-500 bg-primary-50 dark:bg-primary-900/20'
                              : 'border-slate-200 hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-700/50'
                          }`}
                        >
                          <input
                            type="checkbox"
                            checked={isSelected}
                            onChange={() => togglePrivilege(privilege)}
                            className="h-3.5 w-3.5 rounded border-slate-300 text-primary-600 focus:ring-primary-500"
                          />
                          <code className="font-mono">{privilege}</code>
                          {isGranted && (
                            <span className="rounded-full bg-emerald-100 px-1.5 text-[9px] font-bold uppercase text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300">
                              Granted
                            </span>
                          )}
                        </label>
                      )
                    })}
                  </div>
                </div>
              )}
            </div>
          )
        })}
      </div>

      {/* Empty State */}
      {filteredCategories.length === 0 && (
        <div className="text-center py-8 text-slate-500">
          <p>No privileges match your search</p>
          <button
            onClick={() => setSearchQuery('')}
            className="text-primary-600 hover:text-primary-700 text-sm mt-2"
          >
      Clear search
          </button>
        </div>
      )}

      {/* Selected Privileges Preview */}
      {selectedPrivileges.length > 0 && (
        <div className="p-4 bg-slate-50 dark:bg-slate-900/50 rounded-lg">
          <div className="text-sm font-medium mb-2">Selected Privileges:</div>
          <div className="flex flex-wrap gap-2">
            {selectedPrivileges.map((privilege) => (
              <span
                key={privilege}
                className="inline-flex items-center space-x-2 px-3 py-1 bg-primary-100 dark:bg-primary-900/20 text-primary-700 dark:text-primary-300 rounded-full text-sm"
              >
                <code className="font-mono">{privilege}</code>
                <button
                  onClick={() => togglePrivilege(privilege)}
                  className="hover:opacity-70"
                >
                  ×
                </button>
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

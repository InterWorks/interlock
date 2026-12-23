import { lazy, ReactNode, Suspense, useEffect, useState, useMemo } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Settings, Sun, Moon, X } from 'lucide-react'
import { getLogoPath } from '../../utils/themeDetector'
import { toggleTheme as toggleAppTheme, isDarkMode, onThemeChange } from '../../utils/themeManager'
import { useSettings } from '@/hooks/useSettings'
import { useSetupStatus } from '@/hooks/useSetup'
import { NAV_ITEMS } from '@/config/navigation'
import { API_BASE_URL } from '@/api/client'
import SetupWizardModal from '@/components/setup/SetupWizardModal'
import { SetupWizardHeader } from '@/components/setup/SetupWizardHeader'
import { SessionExpiredBanner } from '@/components/ui/SessionExpiredBanner'

const SettingsPage = lazy(() => import('@/pages/Settings'))

interface LayoutProps {
  children: ReactNode
}

export default function Layout({ children }: LayoutProps) {
  const location = useLocation()
  const [logoPath, setLogoPath] = useState(() => getLogoPath('large'))
  const [isDark, setIsDark] = useState(() => isDarkMode())
  const [activePanel, setActivePanel] = useState<'setup' | 'settings' | null>(null)
  const { data: settings } = useSettings()
  const { data: setupStatus, isLoading: setupLoading } = useSetupStatus()

  useEffect(() => {
    // Listen for theme changes
    const unsubscribe = onThemeChange((dark) => {
      setIsDark(dark)
      setLogoPath(getLogoPath('large'))
    })

    return unsubscribe
  }, [])

  const handleToggleTheme = () => {
    const newIsDark = toggleAppTheme()
    setIsDark(newIsDark)
    setLogoPath(getLogoPath('large'))
  }

  const isActive = (path: string) => location.pathname === path

  const navItems = useMemo(() => {
    if (!settings) return NAV_ITEMS

    return NAV_ITEMS.filter((item) => {
      const pageSetting = settings[item.id]
      return pageSetting?.visible !== false
    })
  }, [settings])

  return (
    <div
      className="flex h-screen"
      style={{
        backgroundColor: `rgb(var(--color-bg-secondary))`,
        color: `rgb(var(--color-text-primary))`,
      }}
    >
      <SessionExpiredBanner />
      {/* Sidebar */}
      <aside
        className="w-64 border-r shadow-sm flex flex-col"
        style={{
          backgroundColor: `rgb(var(--color-bg-primary))`,
          borderColor: `rgb(var(--color-border-light))`,
        }}
      >
        <div className="p-6 flex items-center justify-center">
          <img src={logoPath} alt="InterLock" className="h-12 object-contain" />
        </div>

        <nav className="mt-4 space-y-1 px-4 flex-1 overflow-y-auto">
          {navItems.map((item) => (
            <Link
              key={item.path}
              to={item.path}
              className={`flex items-center space-x-3 px-4 py-2 rounded-lg transition-colors ${isActive(item.path) ? 'font-semibold' : ''}`}
              style={{
                backgroundColor: isActive(item.path)
                  ? `rgba(var(--color-brand-primary), 0.1)`
                  : 'transparent',
                color: isActive(item.path)
                  ? `rgb(var(--color-brand-primary))`
                  : `rgb(var(--color-text-secondary))`,
              }}
              onMouseEnter={(e) => {
                if (!isActive(item.path)) {
                  e.currentTarget.style.backgroundColor = `rgb(var(--color-bg-tertiary))`
                }
              }}
              onMouseLeave={(e) => {
                if (!isActive(item.path)) {
                  e.currentTarget.style.backgroundColor = 'transparent'
                }
              }}
            >
              <item.icon size={18} className="text-primary-600" />
              <span className="text-sm">{item.label}</span>
            </Link>
          ))}
        </nav>

        <div
          className="p-4 border-t"
          style={{
            backgroundColor: `rgb(var(--color-bg-primary))`,
            borderColor: `rgb(var(--color-border-light))`,
          }}
        >
          <button
            onClick={handleToggleTheme}
            className="w-full flex items-center justify-center gap-2 px-3 py-2 mb-3 rounded-lg transition-colors text-sm font-medium"
            style={{
              backgroundColor: `rgb(var(--color-bg-tertiary))`,
              color: `rgb(var(--color-text-primary))`,
            }}
            onMouseEnter={(e) => {
              e.currentTarget.style.backgroundColor = `rgb(var(--color-bg-hover))`
            }}
            onMouseLeave={(e) => {
              e.currentTarget.style.backgroundColor = `rgb(var(--color-bg-tertiary))`
            }}
            title={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
          >
            {isDark ? <Sun size={16} className="text-primary-600" /> : <Moon size={16} className="text-primary-600" />}
            <span>{isDark ? 'Light' : 'Dark'}</span>
          </button>
          <div
            className="text-xs"
            style={{ color: `rgb(var(--color-text-secondary))` }}
          >
            <p>API: {API_BASE_URL || window.location.origin}</p>
            <p className="mt-1">Docs: /api/docs</p>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <main
        className="flex-1 overflow-auto"
        style={{
          backgroundColor: `rgb(var(--color-bg-secondary))`,
          color: `rgb(var(--color-text-primary))`,
        }}
      >
        <div className="fixed top-4 right-4 z-50 flex w-[min(92vw,560px)] flex-col items-end gap-2">
          <div className="flex items-center gap-2">
            <div className="flex h-10 overflow-hidden rounded-xl border border-slate-200 bg-white/95 shadow-lg backdrop-blur dark:border-slate-700 dark:bg-slate-900/95">
              {setupStatus ? (
                <SetupWizardHeader
                  status={setupStatus}
                  isCollapsed
                  onToggle={() => setActivePanel((panel) => panel === 'setup' ? null : 'setup')}
                />
              ) : (
                <div className="flex items-center px-3 text-xs text-slate-500">Checking setup...</div>
              )}
            </div>
            <button
              type="button"
              onClick={() => setActivePanel((panel) => panel === 'settings' ? null : 'settings')}
              aria-expanded={activePanel === 'settings'}
              aria-label={activePanel === 'settings' ? 'Close Settings' : 'Open Settings'}
              title={activePanel === 'settings' ? 'Close Settings' : 'Settings'}
              className="flex h-10 shrink-0 items-center gap-2 rounded-xl border border-slate-200 bg-white/95 px-3 text-xs font-semibold text-slate-600 shadow-lg transition-colors hover:text-primary-600 dark:border-slate-700 dark:bg-slate-900/95 dark:text-slate-400 dark:hover:text-primary-400"
            >
              {activePanel === 'settings' ? <X size={20} /> : <Settings size={20} />}
              <span>Settings</span>
            </button>
          </div>
          {activePanel && (
            <div className="max-h-[calc(100vh-5rem)] w-full overflow-y-auto rounded-xl border border-slate-200 bg-slate-50 p-4 shadow-2xl dark:border-slate-700 dark:bg-slate-950">
              {activePanel === 'setup' ? (
                <SetupWizardModal
                  setupStatus={setupStatus}
                  isLoading={setupLoading}
                  isExpanded
                  onToggle={() => setActivePanel(null)}
                />
              ) : (
                <Suspense fallback={<div className="flex min-h-64 items-center justify-center text-sm text-slate-500">Loading settings...</div>}>
                  <SettingsPage />
                </Suspense>
              )}
            </div>
          )}
        </div>
        <div className="p-8 max-w-[1600px] mx-auto">
          {children}
        </div>
      </main>
    </div>
  )
}

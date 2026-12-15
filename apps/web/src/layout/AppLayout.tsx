import {
  Activity,
  Box,
  ClipboardList,
  Cpu,
  Factory,
  FileText,
  Gauge,
  History,
  Layers,
  LayoutDashboard,
  ListChecks,
  ListTree,
  LogOut,
  Menu,
  Orbit,
  Plane,
  Radio,
  Search,
  Settings,
} from 'lucide-react'
import { useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'

import { useAuth } from '@/lib/auth/AuthContext'
import { cn } from '@/lib/utils'

const groups = [
  {
    title: 'Flight operations',
    items: [
      { to: '/dashboard', label: 'Flight review', icon: Activity },
      {
        to: '/campaigns',
        label: 'Test campaigns',
        icon: ClipboardList,
        permission: 'engineering:read',
      },
      { to: '/flights', label: 'Flights & logs', icon: Plane, permission: 'engineering:read' },
      { to: '/reports', label: 'Reports', icon: FileText, permission: 'engineering:read' },
    ],
  },
  {
    title: 'Engineering',
    items: [
      {
        to: '/quality',
        label: 'Quality',
        icon: ListChecks,
        permission: 'engineering:read',
      },
      { to: '/production', label: 'Production', icon: Factory, permission: 'engineering:read' },
      { to: '/simulator', label: 'Simulator', icon: Gauge, permission: 'engineering:read' },
      { to: '/evidence', label: 'Evidence search', icon: Search, permission: 'engineering:read' },
    ],
  },
  {
    title: 'Asset records',
    items: [
      { to: '/vehicles', label: 'Vehicles', icon: Box, permission: 'vehicle:read' },
      { to: '/configurations', label: 'Configurations', icon: Layers, permission: 'vehicle:read' },
      { to: '/parts', label: 'Parts & inventory', icon: Cpu, permission: 'part:read' },
      { to: '/boms', label: 'Bills of materials', icon: ListTree, permission: 'bom:read' },
    ],
  },
  {
    title: 'Workspace',
    items: [
      { to: '/overview', label: 'Management overview', icon: LayoutDashboard },
      { to: '/audit', label: 'Audit trail', icon: History, permission: 'audit:read' },
      { to: '/health', label: 'System health', icon: Radio },
      { to: '/admin', label: 'Administration', icon: Settings, permission: 'identity:admin' },
    ],
  },
] as const

export function AppLayout(): JSX.Element {
  const { user, logout, can } = useAuth()
  const [menuOpen, setMenuOpen] = useState(false)
  const { pathname } = useLocation()
  const group = groups.find(({ items }) => items.some((item) => item.to === pathname))
  const current = group?.items.find((item) => item.to === pathname)
  const email = user?.email ?? ''
  return (
    <div className="workspace-shell">
      <aside className="workspace-sidebar">
        <div className="workspace-brand">
          <Link to="/dashboard" onClick={() => setMenuOpen(false)}>
            <span className="brand-mark">
              <Orbit size={22} aria-hidden="true" />
            </span>
            <span>
              AeroTrace<small>Engineering workspace</small>
            </span>
          </Link>
          <div className="flex items-center gap-1 md:hidden">
            <button
              type="button"
              className="workspace-menu"
              onClick={() => void logout()}
              aria-label="Sign out"
              title="Sign out"
            >
              <LogOut size={18} />
            </button>
            <button
              type="button"
              className="workspace-menu"
              aria-controls="workspace-nav"
              aria-expanded={menuOpen}
              aria-label="Toggle navigation"
              onClick={() => setMenuOpen(!menuOpen)}
            >
              <Menu size={22} />
            </button>
          </div>
        </div>
        <nav
          id="workspace-nav"
          aria-label="Workspace"
          className={cn('workspace-nav', menuOpen && 'is-open')}
        >
          {groups.map(({ title, items }) => {
            const visible = items.filter((item) => !('permission' in item) || can(item.permission))
            return (
              visible.length > 0 && (
                <div key={title} className="workspace-nav-group">
                  <p>{title}</p>
                  {visible.map(({ to, label, icon: Icon }) => (
                    <NavLink key={to} to={to} onClick={() => setMenuOpen(false)}>
                      <Icon size={16} aria-hidden="true" /> {label}
                    </NavLink>
                  ))}
                </div>
              )
            )
          })}
        </nav>
        <div className="workspace-account">
          <span className="workspace-avatar" aria-hidden="true">
            {email.slice(0, 1).toUpperCase() || 'A'}
          </span>
          <div className="min-w-0 flex-1">
            <div className="truncate text-xs font-semibold" title={email}>
              {email || 'Signed in'}
            </div>
            <div className="truncate text-xs text-slate-400">{user?.roles.join(', ')}</div>
          </div>
          <button
            type="button"
            onClick={() => void logout()}
            aria-label="Sign out"
            title="Sign out"
          >
            <LogOut size={17} />
          </button>
        </div>
      </aside>
      <div className="min-w-0 flex-1">
        <header className="workspace-bar">
          <div className="workspace-breadcrumb">
            {group && (
              <>
                <span>{group.title}</span>
                <span aria-hidden="true">/</span>
              </>
            )}
            <strong>{current?.label ?? 'Workspace'}</strong>
          </div>
          <div className="workspace-environment">
            <span /> Synthetic data only
          </div>
        </header>
        <main className="workspace-main">
          <Outlet />
        </main>
      </div>
    </div>
  )
}

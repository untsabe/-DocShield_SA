import { History, Info, Lock, Menu, ScanLine, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { ErrorBoundary } from './ErrorBoundary'
import { Logo } from './Logo'

const NAV = [
  { to: '/scan', label: 'Scan a Document', icon: ScanLine },
  { to: '/history', label: 'My Scans', icon: History },
  { to: '/how-it-works', label: 'How It Works', icon: Info },
  { to: '/privacy', label: 'Privacy', icon: Lock },
]

const YEAR = new Date().getFullYear()

export function Layout() {
  const [open, setOpen] = useState(false)
  const { pathname } = useLocation()
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [pathname])

  return (
    <div className="flex min-h-screen flex-col">
      <header className="no-print sticky top-0 z-30 border-b border-slate-200/70 bg-white/90 backdrop-blur">
        <div className="container-page flex h-16 items-center justify-between">
          <Logo />
          <nav className="hidden items-center gap-1 md:flex" aria-label="Main">
            {NAV.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                className={({ isActive }) =>
                  `flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition ${
                    isActive ? 'bg-brand-50 text-brand-700' : 'text-ink-soft hover:bg-slate-50 hover:text-ink'
                  }`
                }
              >
                <Icon className="h-4 w-4" aria-hidden="true" />
                {label}
              </NavLink>
            ))}
          </nav>
          <button
            className="rounded-lg p-2 text-ink-soft hover:bg-slate-100 md:hidden"
            onClick={() => setOpen((o) => !o)}
            aria-label={open ? 'Close menu' : 'Open menu'}
            aria-expanded={open}
          >
            {open ? <X className="h-6 w-6" /> : <Menu className="h-6 w-6" />}
          </button>
        </div>
        {open && (
          <nav className="border-t border-slate-200 bg-white md:hidden" aria-label="Mobile">
            <div className="container-page flex flex-col py-2">
              {NAV.map(({ to, label, icon: Icon }) => (
                <NavLink
                  key={to}
                  to={to}
                  onClick={() => setOpen(false)}
                  className={({ isActive }) =>
                    `flex items-center gap-3 rounded-lg px-3 py-3 text-sm font-medium ${
                      isActive ? 'bg-brand-50 text-brand-700' : 'text-ink-soft'
                    }`
                  }
                >
                  <Icon className="h-5 w-5" aria-hidden="true" />
                  {label}
                </NavLink>
              ))}
            </div>
          </nav>
        )}
      </header>

      <main className="flex-1">
        <ErrorBoundary key={pathname}>
          <Outlet />
        </ErrorBoundary>
      </main>

      <footer className="no-print border-t border-slate-200 bg-slate-50/60">
        <div className="container-page grid gap-8 py-10 sm:grid-cols-[2fr_1fr_1fr]">
          <div>
            <Logo />
            <p className="mt-3 max-w-sm text-sm text-ink-muted">
              Privacy-focused document fraud screening for South African businesses, property professionals and
              individuals.
            </p>
          </div>
          <div>
            <h3 className="text-sm font-semibold">Product</h3>
            <ul className="mt-3 space-y-2 text-sm text-ink-muted">
              <li><Link className="hover:text-brand-600" to="/scan">Scan a Document</Link></li>
              <li><Link className="hover:text-brand-600" to="/how-it-works">How It Works</Link></li>
              <li><Link className="hover:text-brand-600" to="/history">My Scans</Link></li>
            </ul>
          </div>
          <div>
            <h3 className="text-sm font-semibold">Trust</h3>
            <ul className="mt-3 space-y-2 text-sm text-ink-muted">
              <li><Link className="hover:text-brand-600" to="/privacy">Privacy &amp; POPIA</Link></li>
              <li><Link className="hover:text-brand-600" to="/how-it-works#limits">Limitations</Link></li>
            </ul>
          </div>
        </div>
        <div className="border-t border-slate-200">
          <p className="container-page py-4 text-xs text-ink-muted">
            DocShield SA identifies potential document issues. It does not authenticate identities or confirm whether a
            document is genuine. Injection screening uses Prompt Guard 2 (Built with Llama). © {YEAR} DocShield SA.
          </p>
        </div>
      </footer>
    </div>
  )
}

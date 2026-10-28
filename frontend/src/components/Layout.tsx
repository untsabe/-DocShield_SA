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
      <header className="no-print sticky top-0 z-30 border-b border-ink/10 bg-white/95 backdrop-blur">
        <div className="container-page flex h-16 items-center justify-between">
          <Logo />
          <nav className="hidden items-center gap-6 md:flex" aria-label="Main">
            {NAV.filter((n) => n.to !== '/scan').map(({ to, label }) => (
              <NavLink
                key={to}
                to={to}
                className={({ isActive }) =>
                  `border-b-2 py-1 text-sm font-medium transition ${
                    isActive ? 'border-brand-600 text-ink' : 'border-transparent text-ink-soft hover:border-ink/20 hover:text-ink'
                  }`
                }
              >
                {label}
              </NavLink>
            ))}
            <Link to="/scan" className="btn-primary px-4 py-2">
              <ScanLine className="h-4 w-4" aria-hidden="true" /> Scan a document
            </Link>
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

      <footer className="no-print border-t-4 border-brand-600 bg-brand-50">
        <div className="container-page grid gap-8 py-10 sm:grid-cols-[2fr_1fr_1fr]">
          <div>
            <Logo />
            <p className="mt-3 max-w-sm text-sm text-ink-soft">
              A second pair of eyes for every invoice, contract and supplier letter. Built for South African SMMEs.
            </p>
          </div>
          <div>
            <h3 className="text-sm font-semibold text-brand-700">Product</h3>
            <ul className="mt-3 space-y-2 text-sm text-ink-soft">
              <li><Link className="hover:text-brand-600 hover:underline" to="/scan">Scan a Document</Link></li>
              <li><Link className="hover:text-brand-600 hover:underline" to="/how-it-works">How It Works</Link></li>
              <li><Link className="hover:text-brand-600 hover:underline" to="/history">My Scans</Link></li>
            </ul>
          </div>
          <div>
            <h3 className="text-sm font-semibold text-brand-700">Trust</h3>
            <ul className="mt-3 space-y-2 text-sm text-ink-soft">
              <li><Link className="hover:text-brand-600 hover:underline" to="/privacy">Privacy &amp; POPIA</Link></li>
              <li><Link className="hover:text-brand-600 hover:underline" to="/how-it-works#limits">Limitations</Link></li>
            </ul>
          </div>
        </div>
        <div className="bg-brand-600">
          <p className="container-page py-4 text-xs text-brand-50">
            DocShield SA flags risk signals in documents. It cannot prove a document is safe or genuine, so always confirm
            payment details with the sender. Injection screening uses Prompt Guard 2 (Built with Llama). © {YEAR} DocShield SA.
          </p>
        </div>
      </footer>
    </div>
  )
}

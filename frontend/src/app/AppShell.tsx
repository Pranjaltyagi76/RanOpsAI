import { Menu, X } from 'lucide-react'
import { useState } from 'react'
import { NavLink, Outlet, ScrollRestoration, useNavigation } from 'react-router'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { BackendStatusBanner } from './BackendStatusBanner'
import { NAV_ITEMS } from './navigation'

function Logo() {
  return (
    <NavLink to="/" className="flex items-center gap-2 font-semibold tracking-tight">
      <img src="/favicon.svg" alt="" className="size-7" />
      <span>
        RANOps <span className="text-primary">AI</span>
      </span>
    </NavLink>
  )
}

function NavItems({ id, onNavigate }: { id?: string; onNavigate?: () => void }) {
  return (
    <nav id={id} aria-label="Main" className="flex flex-col gap-1">
      {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
        <NavLink
          key={to}
          to={to}
          end={to === '/'}
          onClick={onNavigate}
          className={({ isActive }) =>
            cn(
              'flex shrink-0 items-center gap-2 rounded-md px-3 py-2 text-sm text-muted-foreground transition-colors hover:bg-accent hover:text-accent-foreground',
              isActive && 'bg-accent font-medium text-foreground',
            )
          }
        >
          <Icon className="size-4" aria-hidden />
          {label}
        </NavLink>
      ))}
    </nav>
  )
}

/** The code of a page is loaded on its first visit. Quick loads show nothing. */
function NavigationProgress() {
  if (useNavigation().state === 'idle') return null
  return (
    <div role="status" className="fixed inset-x-0 top-0 z-20 h-0.5 overflow-hidden">
      <div className="h-full w-1/3 animate-[progress_1s_ease-in-out_200ms_infinite_backwards] bg-primary" />
      <span className="sr-only">Loading page…</span>
    </div>
  )
}

export function AppShell() {
  const [menuOpen, setMenuOpen] = useState(false)
  const MenuIcon = menuOpen ? X : Menu
  return (
    <div className="flex min-h-dvh">
      <a
        href="#main"
        className="fixed top-2 left-2 z-30 -translate-y-20 rounded-md bg-primary px-3 py-2 text-sm font-medium text-primary-foreground focus:translate-y-0"
      >
        Skip to content
      </a>
      <NavigationProgress />
      {/* The first page after a full load always has the key "default": tell those apart by path. */}
      <ScrollRestoration
        getKey={({ key, pathname }) => (key === 'default' ? pathname : key)}
      />
      <aside className="sticky top-0 hidden h-dvh w-60 shrink-0 flex-col gap-6 border-r bg-card/40 p-4 md:flex">
        <Logo />
        <NavItems />
        <p className="mt-auto text-xs leading-relaxed text-muted-foreground">
          Independent simulation for learning and portfolio use. Not an Airspan product; no real
          network equipment is involved.
        </p>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-10 flex flex-col gap-3 border-b bg-background/85 px-4 py-3 backdrop-blur md:px-8">
          <div className="flex items-center justify-between gap-3">
            <div className="md:hidden">
              <Logo />
            </div>
            <Badge variant="outline" className="ml-auto border-warning/50 text-warning">
              Synthetic demo data
            </Badge>
            <Button
              size="icon"
              variant="outline"
              className="md:hidden"
              aria-expanded={menuOpen}
              aria-controls="menu"
              aria-label="Menu"
              onClick={() => setMenuOpen((open) => !open)}
            >
              <MenuIcon aria-hidden />
            </Button>
          </div>
          {menuOpen && (
            <div
              className="md:hidden"
              onKeyDown={(event) => event.key === 'Escape' && setMenuOpen(false)}
            >
              <NavItems id="menu" onNavigate={() => setMenuOpen(false)} />
            </div>
          )}
          <BackendStatusBanner />
        </header>

        <main id="main" tabIndex={-1} className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 outline-none md:px-8 md:py-8">
          <Outlet />
        </main>
      </div>
    </div>
  )
}

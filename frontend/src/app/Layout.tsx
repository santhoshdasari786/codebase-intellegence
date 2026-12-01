import { Link, NavLink, Outlet } from 'react-router'

export function Layout() {
  return (
    <div className="flex min-h-dvh flex-col">
      <a
        href="#content"
        className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-10 focus:rounded-md focus:bg-accent focus:px-3 focus:py-2 focus:text-on-accent"
      >
        Skip to content
      </a>
      <header className="border-b border-line bg-panel">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-3 sm:px-6">
          <Link to="/" className="flex items-center gap-2.5 font-semibold">
            <img src="/favicon.svg" alt="" className="size-7" />
            <span>Codebase Intelligence</span>
          </Link>
          <nav aria-label="Main">
            <NavLink
              to="/"
              end
              className="rounded-md px-3 py-1.5 text-sm text-muted hover:text-ink aria-[current=page]:bg-accent-soft aria-[current=page]:text-ink"
            >
              Repositories
            </NavLink>
          </nav>
        </div>
      </header>
      <main
        id="content"
        tabIndex={-1}
        className="mx-auto w-full max-w-7xl flex-1 px-4 py-8 focus-visible:outline-none sm:px-6"
      >
        <Outlet />
      </main>
    </div>
  )
}

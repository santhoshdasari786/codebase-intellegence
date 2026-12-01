import { NavLink } from 'react-router'

const TABS = [
  ['', 'Overview'],
  ['chat', 'Chat'],
  ['files', 'Files'],
  ['endpoints', 'Endpoints'],
  ['dependencies', 'Dependencies'],
] as const

export function RepositoryTabs({ repositoryId }: { repositoryId: string }) {
  const base = `/repositories/${encodeURIComponent(repositoryId)}`
  return (
    <nav aria-label="Repository" className="mb-6 border-b border-line">
      <ul className="-mb-px flex flex-wrap gap-x-1">
        {TABS.map(([path, label]) => (
          <li key={label}>
            <NavLink
              to={path ? `${base}/${path}` : base}
              end={path === ''}
              className="block border-b-2 border-transparent px-3 py-2 text-sm text-muted hover:text-ink aria-[current=page]:border-accent aria-[current=page]:font-medium aria-[current=page]:text-ink"
            >
              {label}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  )
}

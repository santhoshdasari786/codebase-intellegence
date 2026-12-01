import { useId, useMemo, useState } from 'react'
import { Link } from 'react-router'
import type { FileNode } from '../../api/explorer'
import { filePath } from '../../components/paths'
import { buildTree, type Folder } from './tree'

interface Props {
  repositoryId: string
  selected: string
}

function FolderRow({
  name,
  path,
  folder,
  ...props
}: Props & { name: string; path: string; folder: Folder }) {
  const id = useId()
  // The folders leading to the open file start open.
  const [chosen, setChosen] = useState<boolean | null>(null)
  const open = chosen ?? props.selected.startsWith(`${path}/`)
  return (
    <li>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        onClick={() => {
          setChosen(!open)
        }}
        className="flex w-full items-center gap-1.5 rounded px-1.5 py-1 text-left text-sm break-all hover:bg-accent-soft"
      >
        <span aria-hidden="true" className="w-3 text-muted">
          {open ? '▾' : '▸'}
        </span>
        {name}
      </button>
      {open && (
        <div id={id} className="ml-3 border-l border-line pl-1.5">
          <Level {...props} folder={folder} path={`${path}/`} />
        </div>
      )}
    </li>
  )
}

function Level({ folder, path, ...props }: Props & { folder: Folder; path: string }) {
  return (
    <ul>
      {[...folder.folders].map(([name, child]) => (
        <FolderRow key={name} {...props} name={name} path={`${path}${name}`} folder={child} />
      ))}
      {folder.files.map(({ name, file }) => (
        <li key={file.id}>
          <Link
            to={filePath(props.repositoryId, file.path)}
            aria-current={file.path === props.selected ? 'page' : undefined}
            className="flex items-baseline justify-between gap-2 rounded py-1 pr-1.5 pl-6 text-sm hover:bg-accent-soft aria-[current=page]:bg-accent-soft aria-[current=page]:font-medium"
          >
            <span className="break-all">{name}</span>
            {file.language && <span className="shrink-0 text-xs text-muted">{file.language}</span>}
          </Link>
        </li>
      ))}
    </ul>
  )
}

export function FileTree({ files, ...props }: Props & { files: FileNode[] }) {
  const root = useMemo(() => buildTree(files), [files])
  return (
    <nav aria-label="Files" className="max-h-96 overflow-auto lg:max-h-[70vh]">
      <Level {...props} folder={root} path="" />
    </nav>
  )
}

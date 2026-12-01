import { useQuery } from '@tanstack/react-query'
import { useEffect, useId, useRef } from 'react'
import { Link } from 'react-router'
import { getFile, listFiles } from '../../api/explorer'
import { CodeView } from '../../components/CodeView'
import { ErrorState } from '../../components/ErrorState'
import type { LineRange } from '../../components/lines'
import { Loading } from '../../components/Loading'
import { filePath } from '../../components/paths'
import { secondaryButton } from '../../components/styles'
import { useMediaQuery } from '../../components/useMediaQuery'

/** What to show beside the chat. */
export interface SourceTarget {
  path: string
  /** Looked up by path when not known. */
  fileId: string | null
  lines?: LineRange
  /** Set for a citation from an earlier version: its saved text is shown instead. */
  excerpt?: string
}

/** Wide enough to hold the list, the chat and the source side by side. */
const WIDE = '(min-width: 1280px)'

function CurrentFile({
  repositoryId,
  version,
  target,
}: {
  repositoryId: string
  version: string
  target: SourceTarget
}) {
  const tree = useQuery({
    queryKey: ['files', repositoryId, version],
    queryFn: ({ signal }) => listFiles(repositoryId, signal),
    enabled: target.fileId === null,
  })
  const fileId = target.fileId ?? tree.data?.files.find((file) => file.path === target.path)?.id
  const file = useQuery({
    queryKey: ['file', repositoryId, fileId],
    queryFn: ({ signal }) => getFile(repositoryId, fileId ?? '', signal),
    enabled: fileId !== undefined,
  })
  const error = tree.error ?? file.error
  if (error) return <ErrorState error={error} />
  if (tree.data && fileId === undefined) {
    return <p className="text-sm text-muted">This file is not in the current version.</p>
  }
  if (!file.data) return <Loading />
  return (
    <>
      <p className="mb-2 text-sm">
        <Link
          to={filePath(repositoryId, target.path, target.lines)}
          className="text-accent underline underline-offset-2"
        >
          Open in files
        </Link>
      </p>
      <CodeView
        content={file.data.content}
        language={file.data.language}
        label={target.path}
        highlight={target.lines}
      />
    </>
  )
}

interface Props {
  repositoryId: string
  version: string
  target: SourceTarget
  onClose: () => void
}

function Contents({
  repositoryId,
  version,
  target,
  onClose,
  titleId,
}: Props & { titleId: string }) {
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    heading.current?.focus()
  }, [target])

  return (
    <>
      <div className="mb-3 flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p id={titleId} className="text-xs font-medium text-muted uppercase">
            Source
          </p>
          <h2 ref={heading} tabIndex={-1} className="font-mono text-sm font-semibold break-all">
            {target.path}
          </h2>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close source"
          className={secondaryButton}
        >
          Close
        </button>
      </div>
      {target.excerpt === undefined ? (
        <CurrentFile repositoryId={repositoryId} version={version} target={target} />
      ) : (
        <>
          <p className="mb-2 rounded-md bg-warning-soft px-3 py-2 text-xs">
            This citation is from an earlier version of the repository. This is the text saved with
            the answer.
          </p>
          <CodeView
            content={target.excerpt}
            language={null}
            label={target.path}
            firstLine={target.lines?.start ?? 1}
          />
        </>
      )}
    </>
  )
}

/** Beside the chat on a wide screen, and a full-height sheet on a narrow one. */
export function SourcePanel(props: Props) {
  const titleId = useId()
  const wide = useMediaQuery(WIDE)
  const sheet = useRef<HTMLDialogElement>(null)
  const { onClose } = props

  useEffect(() => {
    const element = sheet.current
    if (element && !element.open) element.showModal()
  }, [wide])

  useEffect(() => {
    if (!wide) return
    const close = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && !event.defaultPrevented) onClose()
    }
    document.addEventListener('keydown', close)
    return () => {
      document.removeEventListener('keydown', close)
    }
  }, [wide, onClose])

  if (wide) {
    return (
      <aside
        aria-labelledby={titleId}
        className="sticky top-4 min-w-0 self-start rounded-xl border border-line bg-panel p-4"
      >
        <Contents {...props} titleId={titleId} />
      </aside>
    )
  }
  return (
    <dialog
      ref={sheet}
      aria-labelledby={titleId}
      onCancel={(event) => {
        event.preventDefault()
        onClose()
      }}
      className="m-0 ml-auto h-dvh max-h-none w-full max-w-2xl overflow-auto border-l border-line bg-panel p-4 text-ink backdrop:bg-black/50"
    >
      <Contents {...props} titleId={titleId} />
    </dialog>
  )
}

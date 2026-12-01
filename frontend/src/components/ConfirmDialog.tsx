import { type ReactNode, useEffect, useId, useRef } from 'react'
import { ErrorState } from './ErrorState'
import { dangerButton, secondaryButton } from './styles'

interface Props {
  title: string
  children: ReactNode
  confirmLabel: string
  pending: boolean
  error: unknown
  onCancel: () => void
  onConfirm: () => void
}

/** A modal confirmation. The browser keeps focus inside it while it is open. */
export function ConfirmDialog({
  title,
  children,
  confirmLabel,
  pending,
  error,
  onCancel,
  onConfirm,
}: Props) {
  const id = useId()
  const dialog = useRef<HTMLDialogElement>(null)
  const cancelButton = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    const element = dialog.current
    if (element && !element.open) element.showModal()
    // The safe choice is focused first.
    cancelButton.current?.focus()
  }, [])

  function cancel() {
    if (pending) return
    dialog.current?.close()
    onCancel()
  }

  return (
    <dialog
      ref={dialog}
      aria-labelledby={`${id}-title`}
      aria-describedby={`${id}-text`}
      onCancel={(event) => {
        // The Escape key: close through the same path as the button.
        event.preventDefault()
        cancel()
      }}
      className="m-auto w-[min(28rem,calc(100vw-2rem))] rounded-xl border border-line bg-panel p-5 text-ink backdrop:bg-black/50"
    >
      <h2 id={`${id}-title`} className="text-lg font-semibold break-words">
        {title}
      </h2>
      <p id={`${id}-text`} className="mt-2 text-sm text-muted">
        {children}
      </p>
      {error !== null && error !== undefined && (
        <div className="mt-3">
          <ErrorState error={error} />
        </div>
      )}
      <div className="mt-5 flex flex-wrap justify-end gap-2">
        <button
          ref={cancelButton}
          type="button"
          onClick={cancel}
          disabled={pending}
          className={secondaryButton}
        >
          Cancel
        </button>
        <button type="button" onClick={onConfirm} disabled={pending} className={dangerButton}>
          {pending ? 'Deleting…' : confirmLabel}
        </button>
      </div>
    </dialog>
  )
}

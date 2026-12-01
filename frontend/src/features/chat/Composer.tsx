import { type KeyboardEvent, type Ref, useId } from 'react'
import { ErrorState } from '../../components/ErrorState'
import { primaryButton, secondaryButton, textInput } from '../../components/styles'
import { FILE_KINDS, type Filters, SYMBOL_KINDS } from './filters'

interface Props {
  value: string
  onChange: (value: string) => void
  onSend: () => void
  onStop: () => void
  running: boolean
  sending: boolean
  disabled: boolean
  limit: number
  languages: string[]
  filters: Filters
  onFilters: (filters: Filters) => void
  endpoint: string | null
  onClearEndpoint: () => void
  error: unknown
  inputRef: Ref<HTMLTextAreaElement>
}

function Select<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string
  value: T | undefined
  options: [T, string][]
  onChange: (value: T[]) => void
}) {
  return (
    <label className="block text-xs font-medium">
      {label}
      <select
        value={value ?? ''}
        onChange={(event) => {
          const chosen = options.find(([option]) => option === event.target.value)
          onChange(chosen ? [chosen[0]] : [])
        }}
        className={`${textInput} mt-1 font-normal`}
      >
        <option value="">Any</option>
        {options.map(([option, text]) => (
          <option key={option} value={option}>
            {text}
          </option>
        ))}
      </select>
    </label>
  )
}

export function Composer({ inputRef, ...props }: Props) {
  const { value, filters, onFilters, running, disabled, limit } = props
  const id = useId()
  const blocked = running || props.sending || value.trim() === ''
  const active =
    filters.languages.length +
    filters.file_kinds.length +
    filters.symbol_kinds.length +
    (filters.path_prefix ? 1 : 0)

  function keyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    // Not while an input method is composing a character.
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
    event.preventDefault()
    if (!blocked) props.onSend()
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        if (!blocked) props.onSend()
      }}
      className="space-y-2 rounded-xl border border-line bg-panel p-3"
    >
      {props.error !== null && <ErrorState error={props.error} />}
      {props.endpoint && (
        <p className="flex flex-wrap items-center gap-2 text-xs">
          <span className="rounded-full bg-accent-soft px-2.5 py-0.5 font-mono break-all">
            About {props.endpoint}
          </span>
          <button
            type="button"
            onClick={props.onClearEndpoint}
            className="text-muted underline underline-offset-2"
          >
            Remove
          </button>
        </p>
      )}
      <label htmlFor={id} className="sr-only">
        Your question
      </label>
      <textarea
        ref={inputRef}
        id={id}
        rows={3}
        maxLength={limit}
        value={value}
        disabled={disabled}
        placeholder="Ask about this code"
        onChange={(event) => {
          props.onChange(event.target.value)
        }}
        onKeyDown={keyDown}
        aria-describedby={`${id}-help`}
        className={`${textInput} resize-y`}
      />
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p id={`${id}-help`} className="text-xs text-muted">
          Enter sends, Shift+Enter adds a line.
          {value.length > limit * 0.8 && ` ${value.length} of ${limit} characters.`}
        </p>
        {running ? (
          <button
            // A different key, so a click on Send can never land on Stop's form action.
            key="stop"
            type="button"
            onClick={props.onStop}
            className={secondaryButton}
          >
            Stop
          </button>
        ) : (
          <button key="send" type="submit" disabled={disabled || blocked} className={primaryButton}>
            Send
          </button>
        )}
      </div>
      <details className="text-sm">
        <summary className="cursor-pointer text-xs font-medium text-muted">
          Search filters{active > 0 && ` (${active} on)`}
        </summary>
        <div className="mt-2 grid gap-2 sm:grid-cols-2">
          <Select
            label="Language"
            value={filters.languages[0]}
            options={props.languages.map((name): [string, string] => [name, name])}
            onChange={(languages) => {
              onFilters({ ...filters, languages })
            }}
          />
          <label className="block text-xs font-medium">
            Folder
            <input
              type="text"
              value={filters.path_prefix ?? ''}
              maxLength={200}
              spellCheck={false}
              onChange={(event) => {
                onFilters({ ...filters, path_prefix: event.target.value || null })
              }}
              className={`${textInput} mt-1 font-normal`}
            />
          </label>
          <Select
            label="Kind of file"
            value={filters.file_kinds[0]}
            options={FILE_KINDS}
            onChange={(file_kinds) => {
              onFilters({ ...filters, file_kinds })
            }}
          />
          <Select
            label="Kind of definition"
            value={filters.symbol_kinds[0]}
            options={SYMBOL_KINDS}
            onChange={(symbol_kinds) => {
              onFilters({ ...filters, symbol_kinds })
            }}
          />
        </div>
      </details>
    </form>
  )
}

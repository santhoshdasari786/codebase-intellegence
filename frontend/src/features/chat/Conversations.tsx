import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { type SubmitEvent, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { Link, NavLink } from 'react-router'
import { ApiError } from '../../api/client'
import {
  type Conversation,
  deleteConversation,
  listConversations,
  renameConversation,
} from '../../api/conversations'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { ErrorState } from '../../components/ErrorState'
import { Loading } from '../../components/Loading'
import { secondaryButton, textInput } from '../../components/styles'

const action = 'rounded px-1.5 py-0.5 text-xs text-muted hover:bg-accent-soft hover:text-ink'

function focusOnMount(element: HTMLInputElement | null) {
  element?.focus()
}

function Row({
  conversation,
  to,
  onDelete,
}: {
  conversation: Conversation
  to: string
  onDelete: (trigger: HTMLButtonElement) => void
}) {
  const queryClient = useQueryClient()
  const trigger = useRef<HTMLButtonElement>(null)
  const [editing, setEditing] = useState(false)
  const [title, setTitle] = useState('')

  function finish() {
    flushSync(() => {
      setEditing(false)
    })
    trigger.current?.focus()
  }

  const rename = useMutation({
    mutationFn: (value: string) => renameConversation(conversation.id, value),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['conversations'] })
      finish()
    },
  })

  function submit(event: SubmitEvent) {
    event.preventDefault()
    if (title.trim()) rename.mutate(title.trim())
  }

  if (editing) {
    return (
      <li>
        <form onSubmit={submit} className="space-y-1.5 p-1">
          <input
            aria-label="Conversation title"
            // The field replaces the button that was just used, so it takes the focus.
            ref={focusOnMount}
            value={title}
            maxLength={200}
            onChange={(event) => {
              setTitle(event.target.value)
            }}
            onKeyDown={(event) => {
              if (event.key === 'Escape') {
                event.preventDefault()
                finish()
              }
            }}
            className={textInput}
          />
          {rename.isError && <ErrorState error={rename.error} />}
          <div className="flex gap-2">
            <button type="submit" disabled={rename.isPending} className={action}>
              Save
            </button>
            <button type="button" onClick={finish} className={action}>
              Cancel
            </button>
          </div>
        </form>
      </li>
    )
  }

  return (
    <li className="rounded-md px-1 py-1 has-aria-[current=page]:bg-accent-soft">
      <NavLink
        to={to}
        end
        className="line-clamp-2 px-1.5 text-sm break-words hover:underline aria-[current=page]:font-medium"
      >
        {conversation.title}
      </NavLink>
      <div className="mt-0.5 flex gap-1">
        <button
          ref={trigger}
          type="button"
          aria-label={`Rename ${conversation.title}`}
          onClick={() => {
            rename.reset()
            setTitle(conversation.title)
            setEditing(true)
          }}
          className={action}
        >
          Rename
        </button>
        <button
          type="button"
          aria-label={`Delete ${conversation.title}`}
          onClick={(event) => {
            onDelete(event.currentTarget)
          }}
          className={action}
        >
          Delete
        </button>
      </div>
    </li>
  )
}

export function Conversations({
  repositoryId,
  onDeleted,
}: {
  repositoryId: string
  onDeleted: (id: string) => void
}) {
  const queryClient = useQueryClient()
  const base = `/repositories/${encodeURIComponent(repositoryId)}/chat`
  const fresh = useRef<HTMLAnchorElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  const [target, setTarget] = useState<Conversation | null>(null)

  const list = useInfiniteQuery({
    queryKey: ['conversations', repositoryId],
    queryFn: ({ pageParam, signal }) => listConversations(repositoryId, pageParam, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  })
  const conversations = list.data?.pages.flatMap((page) => page.items) ?? []

  const deletion = useMutation({
    mutationFn: async (conversation: Conversation) => {
      try {
        await deleteConversation(conversation.id)
      } catch (error) {
        // Already gone is what was asked for.
        if (!(error instanceof ApiError && error.code === 'not_found')) throw error
      }
      return conversation
    },
    onSuccess: async (deleted) => {
      // The dialog must be gone before anything outside it can take focus.
      flushSync(() => {
        setTarget(null)
      })
      fresh.current?.focus()
      onDeleted(deleted.id)
      await queryClient.invalidateQueries({ queryKey: ['conversations', repositoryId] })
    },
  })

  return (
    <nav aria-label="Conversations" className="space-y-2">
      <Link ref={fresh} to={base} className={`${secondaryButton} block text-center`}>
        New conversation
      </Link>
      {list.isPending ? (
        <Loading />
      ) : list.isError && conversations.length === 0 ? (
        <ErrorState error={list.error} onRetry={() => void list.refetch()} />
      ) : conversations.length === 0 ? (
        <p className="px-1 text-sm text-muted">No conversations yet.</p>
      ) : (
        <ul className="max-h-48 space-y-1 overflow-y-auto lg:max-h-[60vh]">
          {conversations.map((conversation) => (
            <Row
              key={conversation.id}
              conversation={conversation}
              to={`${base}/${conversation.id}`}
              onDelete={(button) => {
                trigger.current = button
                deletion.reset()
                setTarget(conversation)
              }}
            />
          ))}
        </ul>
      )}
      {list.hasNextPage && (
        <button type="button" onClick={() => void list.fetchNextPage()} className={action}>
          Show more conversations
        </button>
      )}
      {target && (
        <ConfirmDialog
          title={`Delete ${target.title}?`}
          confirmLabel="Delete conversation"
          pending={deletion.isPending}
          error={deletion.error}
          onCancel={() => {
            setTarget(null)
            trigger.current?.focus()
          }}
          onConfirm={() => {
            deletion.mutate(target)
          }}
        >
          Its questions and answers are removed from this computer.
        </ConfirmDialog>
      )}
    </nav>
  )
}

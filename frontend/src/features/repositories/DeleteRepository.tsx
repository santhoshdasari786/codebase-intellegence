import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { ApiError } from '../../api/client'
import { deleteRepository, type Repository } from '../../api/repositories'
import { DeleteDialog } from './DeleteDialog'

/** Delete from the repository's own screen, then go to the list. */
export function DeleteRepository({ repository }: { repository: Repository }) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const trigger = useRef<HTMLButtonElement>(null)
  const [asking, setAsking] = useState(false)
  const deletion = useMutation({
    mutationFn: async () => {
      try {
        await deleteRepository(repository.id)
      } catch (error) {
        // Already gone is what was asked for.
        if (!(error instanceof ApiError && error.code === 'not_found')) throw error
      }
    },
    onSuccess: async () => {
      await navigate('/')
      queryClient.removeQueries({ queryKey: ['repository', repository.id] })
      await queryClient.invalidateQueries({ queryKey: ['repositories'] })
    },
  })

  return (
    <div>
      <button
        ref={trigger}
        type="button"
        onClick={() => {
          deletion.reset()
          setAsking(true)
        }}
        className="rounded-md border border-danger/40 px-3.5 py-2 text-sm font-medium text-danger hover:bg-accent-soft"
      >
        Delete repository
      </button>
      {asking && (
        <DeleteDialog
          name={repository.name}
          pending={deletion.isPending}
          error={deletion.error}
          onCancel={() => {
            setAsking(false)
            trigger.current?.focus()
          }}
          onConfirm={() => {
            deletion.mutate()
          }}
        />
      )}
    </div>
  )
}

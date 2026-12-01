import { type InfiniteData, useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, type Schemas } from '../../api/client'
import type { MessagePage } from '../../api/conversations'
import { askQuestion } from '../../api/sse'
import { OUTCOMES } from './labels'

export type Stage = Schemas['StageData']['stage']

/** An answer that is being written, or that ended without one. */
export interface Live {
  question: string
  questionId: string | null
  text: string
  stage: Stage | null
  running: boolean
  failure: { message: string; reference: string | null } | null
}

type Answers = Partial<Record<string, Live>>

export const messagesKey = (conversationId: string) => ['messages', conversationId]

/** Run questions and keep what arrives, by conversation. Leaving the screen stops them. */
export function useAnswers() {
  const queryClient = useQueryClient()
  const [live, setLive] = useState<Answers>({})
  const running = useRef(new Map<string, AbortController>())
  // How the last answer ended, for people who cannot see it arrive.
  const [ended, setEnded] = useState<{ id: string; text: string } | null>(null)

  useEffect(() => {
    const controllers = running.current
    return () => {
      for (const controller of controllers.values()) controller.abort()
    }
  }, [])

  const change = useCallback((id: string, update: (answer: Live) => Live) => {
    setLive((all) => {
      const answer = all[id]
      return answer ? { ...all, [id]: update(answer) } : all
    })
  }, [])

  const clear = useCallback((id: string) => {
    setLive((all) => ({ ...all, [id]: undefined }))
  }, [])

  const reload = useCallback(
    async (id: string) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: messagesKey(id) }),
        queryClient.invalidateQueries({ queryKey: ['conversations'] }),
      ])
    },
    [queryClient],
  )

  /**
   * Resolves once the server has accepted the question, and rejects if it refuses it.
   * The rest of the answer arrives in `live`.
   */
  const ask = useCallback(
    (id: string, question: Schemas['QuestionCreate']): Promise<void> => {
      const controller = new AbortController()
      running.current.set(id, controller)
      return new Promise((accept, refuse) => {
        let accepted = false
        const failed = (message: string, reference: string | null) => {
          change(id, (answer) => ({
            ...answer,
            running: false,
            text: '',
            failure: { message, reference },
          }))
          void reload(id)
        }
        askQuestion(
          id,
          question,
          (event) => {
            if (event.type === 'started') {
              accepted = true
              setEnded(null)
              setLive((all) => ({
                ...all,
                [id]: {
                  question: question.content,
                  questionId: event.data.question_id,
                  text: '',
                  stage: null,
                  running: true,
                  failure: null,
                },
              }))
              accept()
              void reload(id)
            } else if (event.type === 'stage') {
              change(id, (answer) => ({ ...answer, stage: event.data.stage }))
            } else if (event.type === 'delta') {
              change(id, (answer) => ({ ...answer, text: answer.text + event.data.text }))
            } else if (event.type === 'error') {
              failed(event.data.message, event.data.trace_id)
            } else {
              const outcome = event.data.outcome ? OUTCOMES[event.data.outcome].label : null
              setEnded({ id, text: `Answer ready.${outcome ? ` ${outcome}.` : ''}` })
              // The saved messages replace the live text in one step.
              void reload(id).then(() => {
                clear(id)
              })
            }
          },
          controller.signal,
        )
          .catch((error: unknown) => {
            if (controller.signal.aborted) return
            if (!accepted) {
              refuse(error instanceof Error ? error : new Error('The question was not sent.'))
              return
            }
            failed(error instanceof ApiError ? error.message : 'Something went wrong.', null)
          })
          .finally(() => {
            if (running.current.get(id) === controller) running.current.delete(id)
          })
      })
    },
    [change, clear, reload],
  )

  const stop = useCallback(
    (id: string) => {
      running.current.get(id)?.abort()
      setEnded({ id, text: 'Answer stopped.' })
      const questionId = live[id]?.questionId
      // Shown at once; the server records it a moment later.
      queryClient.setQueryData<InfiniteData<MessagePage>>(
        messagesKey(id),
        (data) =>
          data && {
            ...data,
            pages: data.pages.map((page) => ({
              ...page,
              items: page.items.map((item) =>
                item.id === questionId ? { ...item, status: 'stopped' as const } : item,
              ),
            })),
          },
      )
      clear(id)
      void reload(id)
    },
    [clear, live, queryClient, reload],
  )

  return { live, ended, ask, stop, clear }
}

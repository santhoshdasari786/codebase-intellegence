import { useQuery } from '@tanstack/react-query'
import { ApiError } from '../../api/client'
import { getRepository, isIndexing } from '../../api/repositories'
import { POLL_MILLISECONDS } from './labels'

/** One repository, refreshed while it is being indexed. */
export function useRepository(id: string) {
  const query = useQuery({
    queryKey: ['repository', id],
    queryFn: ({ signal }) => getRepository(id, signal),
    refetchInterval: ({ state }) =>
      state.data && isIndexing(state.data) ? POLL_MILLISECONDS : false,
  })
  const missing =
    query.error instanceof ApiError &&
    (query.error.code === 'not_found' || query.error.code === 'invalid_request')
  return { query, missing }
}

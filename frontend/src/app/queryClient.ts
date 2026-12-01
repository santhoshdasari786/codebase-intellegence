import { QueryClient } from '@tanstack/react-query'
import { ApiError } from '../api/client'

export function createQueryClient({ retry = true } = {}): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        // A request the server refused will be refused again, so only other failures retry.
        retry: (failures, error) => {
          const refused = error instanceof ApiError && error.status >= 400 && error.status < 500
          return retry && !refused && failures < 1
        },
        refetchOnWindowFocus: false,
      },
    },
  })
}

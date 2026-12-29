import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import { api, ApiError, type Session } from '../../shared/api/client'

export const sessionKey = ['session'] as const

/** Return to the sign-in screen and drop everything this person loaded, so nothing is left for the next. */
export function forgetSession(queries: QueryClient) {
  queries.setQueryData(sessionKey, null)
  queries.removeQueries({ predicate: (query) => query.queryKey[0] !== sessionKey[0] })
}

/** The signed-in session, or null when nobody is signed in. */
export function useSession() {
  return useQuery({
    queryKey: sessionKey,
    queryFn: async (): Promise<Session | null> => {
      const { data, response } = await api.GET('/session')
      if (response.status === 401) return null
      if (!data) throw new ApiError(response)
      return data
    },
  })
}

export function useSignIn() {
  const queries = useQueryClient()
  return useMutation({
    mutationFn: async (body: { email: string; password: string }) => {
      const { data, response } = await api.POST('/session', { body })
      if (!data) throw new ApiError(response)
      return data
    },
    onSuccess: (session) => queries.setQueryData(sessionKey, session),
  })
}

export function useSignOut(session: Session) {
  const queries = useQueryClient()
  return useMutation({
    mutationFn: async () => {
      const { response } = await api.DELETE('/session', {
        params: { header: { 'X-CSRF-Token': session.csrf_token } },
      })
      // 401 means the session had already ended, which is what the person asked for.
      if (!response.ok && response.status !== 401) throw new ApiError(response)
    },
    onSuccess: () => forgetSession(queries),
  })
}

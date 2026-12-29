import createClient from 'openapi-fetch'
import type { components, paths } from './schema'

export type Session = components['schemas']['Session']
export type AuditEntry = components['schemas']['AuditEntry']

export const api = createClient<paths>({
  baseUrl: `${window.location.origin}/api/v1`,
  fetch: (request) => fetch(request),
})

/** A request the server answered with an error. Anything else that throws means the server was not reached. */
export class ApiError extends Error {
  readonly status: number
  readonly retryAfter: number | null

  constructor(response: Response) {
    super(`The server answered ${response.status}`)
    this.status = response.status
    this.retryAfter = Number(response.headers.get('Retry-After')) || null
  }
}

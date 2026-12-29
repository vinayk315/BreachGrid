import createClient from 'openapi-fetch'
import type { components, paths } from './schema'

type Schemas = components['schemas']
export type Session = Schemas['Session']
export type AuditEntry = Schemas['AuditEntry']
export type State = Schemas['State']
export type Alert = Schemas['Alert']
export type AlertDetail = Schemas['AlertDetail']
export type Asset = Schemas['Asset']
export type Space = Schemas['Space']
export type Incident = Schemas['Incident']
export type IncidentDetail = Schemas['IncidentDetail']
export type ImportResult = Schemas['ImportResult']
export type Person = Schemas['User']
export type Severity = Schemas['Severity']
export type Status = Schemas['Status']

export const API = `${window.location.origin}/api/v1`
export const api = createClient<paths>({ baseUrl: API, fetch: (request) => fetch(request) })

/** A request the server answered with an error. Anything else that throws means the server was not reached. */
export class ApiError extends Error {
  readonly status: number
  readonly retryAfter: number | null

  constructor(response: Response, detail?: string) {
    super(detail ?? `The server answered ${response.status}.`)
    this.status = response.status
    this.retryAfter = Number(response.headers.get('Retry-After')) || null
  }
}

/** The data of a successful answer. Throws an ApiError with the server's explanation otherwise. */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.response.ok) return result.data as T
  const { error } = result
  const detail =
    typeof error === 'object' && error && 'detail' in error && typeof error.detail === 'string'
      ? error.detail
      : undefined
  throw new ApiError(result.response, detail)
}

export function explain(error: Error): string {
  return error instanceof ApiError
    ? error.message
    : 'The server cannot be reached. Nothing was changed. Try again shortly.'
}

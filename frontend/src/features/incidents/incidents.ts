import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api, unwrap, type Incident, type Session } from '../../shared/api/client'

export interface IncidentChange {
  title?: string
  owner_id?: string | null
  status?: Incident['status']
  note?: string
  add_alerts?: string[]
  remove_alerts?: string[]
}

export function useOpenIncident(session: Session) {
  return useMutation({
    mutationFn: async (body: { title: string; alert_ids: string[] }) =>
      unwrap(await api.POST('/incidents', { params: { header: { 'X-CSRF-Token': session.csrf_token } }, body })),
  })
}

export function useChangeIncident(session: Session) {
  const queries = useQueryClient()
  return useMutation({
    mutationFn: async ({ incident, change }: { incident: Incident; change: IncidentChange }) =>
      unwrap(
        await api.PATCH('/incidents/{id}', {
          params: { path: { id: incident.id }, header: { 'X-CSRF-Token': session.csrf_token } },
          body: { version: incident.version, ...change },
        }),
      ),
    onSettled: () => queries.invalidateQueries({ queryKey: ['incident'] }),
  })
}

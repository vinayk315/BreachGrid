import { useQuery } from '@tanstack/react-query'
import { api, unwrap, type AuditEntry, type Session, type State } from '../../shared/api/client'

const ACTIONS: Record<string, string> = {
  'session.started': 'Signed in',
  'session.ended': 'Signed out',
  'session.refused': 'Sign-in refused',
  'user.created': 'User added',
  'user.password_reset': 'Password reset',
  'user.disabled': 'User disabled',
  'user.enabled': 'User enabled',
  'alert.received': 'Alert received',
  'alert.repeated': 'Alert seen again',
  'alert.changed': 'Alert updated',
  'alert.expired': 'Old alerts removed',
  'asset.changed': 'Device edited',
  'source.created': 'Alert source added',
  'source.disabled': 'Alert source disabled',
  'alert.placed': 'Alert matched to a device',
  'asset.added': 'Device added',
  'asset.removed': 'Device removed',
  'asset.imported': 'Devices imported',
  'space.added': 'Building extended',
  'space.changed': 'Building edited',
  'space.removed': 'Part of building removed',
  'assistant.asked': 'AI analyst asked',
  'incident.opened': 'Incident opened',
  'incident.changed': 'Incident updated',
  'demo.started': 'Simulation started',
}

function who(entry: AuditEntry, session: Session, people: State['people']): string {
  if (entry.actor === session.user.id) return 'You'
  if (entry.actor === 'system') return 'System'
  return people.find((person) => person.id === entry.actor)?.name ?? 'Alert source'
}

/** The most recent audit entries. Administrators only: the server refuses everyone else. */
export function Activity({ session, people }: { session: Session; people: State['people'] }) {
  const { data, error, isPending } = useQuery({
    staleTime: 0,
    queryKey: ['audit'],
    queryFn: async () => {
      return unwrap(await api.GET('/audit', { params: { query: { limit: 50 } } }))
    },
  })

  return (
    <section aria-labelledby="activity">
      <h2 id="activity">Recent activity</h2>
      {isPending && <p className="muted">Loading</p>}
      {error && (
        <p role="alert" className="error">
          Recent activity could not be loaded. Reload the page to try again.
        </p>
      )}
      {data && (
        <div className="table-scroll" tabIndex={0} role="region" aria-labelledby="activity">
          <table>
            <thead>
              <tr>
                <th scope="col">Time</th>
                <th scope="col">Who</th>
                <th scope="col">What</th>
                <th scope="col">From</th>
              </tr>
            </thead>
            <tbody>
              {data.map((entry) => (
                <tr key={entry.seq}>
                  <td>
                    <time dateTime={entry.at}>{new Date(entry.at).toLocaleString()}</time>
                  </td>
                  <td>{who(entry, session, people)}</td>
                  <td>{ACTIONS[entry.action] ?? entry.action}</td>
                  <td>{typeof entry.detail.address === 'string' ? entry.detail.address : ''}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}

import { useQuery } from '@tanstack/react-query'
import { api, ApiError, type AuditEntry, type Session } from '../../shared/api/client'

const ACTIONS: Record<string, string> = {
  'session.started': 'Signed in',
  'session.ended': 'Signed out',
  'session.refused': 'Sign-in refused',
  'user.created': 'User added',
  'user.password_reset': 'Password reset',
  'user.disabled': 'User disabled',
  'user.enabled': 'User enabled',
}

function who(entry: AuditEntry, session: Session): string {
  if (entry.actor === session.user.id) return 'You'
  return entry.actor === 'system' ? 'System' : 'Another user'
}

/** The most recent audit entries. Administrators only: the server refuses everyone else. */
export function Activity({ session }: { session: Session }) {
  const { data, error, isPending } = useQuery({
    queryKey: ['audit'],
    queryFn: async () => {
      const { data, response } = await api.GET('/audit', { params: { query: { limit: 20 } } })
      if (!data) throw new ApiError(response)
      return data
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
                  <td>{who(entry, session)}</td>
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

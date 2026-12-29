import { useQuery } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { api, explain, unwrap, type IncidentDetail, type Session, type State } from '../../shared/api/client'
import { History } from '../../shared/ui/History'
import { SeverityLabel } from '../../shared/ui/labels'
import { showTime, STATUS_NAMES } from '../../shared/ui/names'
import { byUrgency, roomOf, type Building, type Selection } from '../building/model'
import { isActive } from '../live/state'
import { useChangeIncident, type IncidentChange } from './incidents'

interface Props {
  id: string
  building: Building
  state: State
  session: Session
  onSelect: (selection: Selection) => void
}

export function IncidentDetails({ id, building, state, session, onSelect }: Props) {
  const { data: incident, error } = useQuery({
    queryKey: ['incident', id],
    queryFn: async () => unwrap(await api.GET('/incidents/{id}', { params: { path: { id } } })),
  })
  if (!incident)
    return error ? (
      <p role="alert" className="error">
        {explain(error)}
      </p>
    ) : (
      <p className="muted">Loading</p>
    )

  const alerts = [...incident.alerts].sort(byUrgency)
  const places = new Set(alerts.map((alert) => roomOf(building, alert.asset_id)?.space.name ?? 'Unplaced'))
  return (
    <>
      <p className="muted">{incident.status === 'open' ? 'Open incident' : 'Closed incident'}</p>
      <h2>{incident.title}</h2>
      {session.user.role !== 'viewer' && <Handle incident={incident} state={state} session={session} />}
      <dl>
        <dt>Opened</dt>
        <dd>{showTime(incident.created_at)}</dd>
        {incident.closed_at && (
          <>
            <dt>Closed</dt>
            <dd>{showTime(incident.closed_at)}</dd>
          </>
        )}
        <dt>Rooms</dt>
        <dd>{[...places].join(', ') || 'None'}</dd>
      </dl>
      <h3>Alerts</h3>
      {alerts.length === 0 && <p className="muted">All alerts were removed.</p>}
      <ul className="plain">
        {alerts.map((alert) => (
          <li key={alert.id}>
            <SeverityLabel severity={alert.severity} />
            <button type="button" className="link" onClick={() => onSelect({ type: 'alert', id: alert.id })}>
              {alert.title}
            </button>
            <span className="muted"> {STATUS_NAMES[alert.status]}</span>
          </li>
        ))}
      </ul>
      <History
        entries={incident.history}
        people={state.people}
        session={session}
        titles={new Map(alerts.map((alert) => [alert.id, alert.title]))}
      />
    </>
  )
}

function Handle({ incident, state, session }: { incident: IncidentDetail; state: State; session: Session }) {
  const change = useChangeIncident(session)
  const [asking, setAsking] = useState(false)
  const [note, setNote] = useState('')
  const [title, setTitle] = useState(incident.title)
  const closed = incident.status === 'closed'
  const active = incident.alerts.filter(isActive).length
  const send = (fields: IncidentChange) =>
    change.mutate(
      { incident, change: fields },
      {
        onSuccess: () => {
          setAsking(false)
          setNote('')
        },
      },
    )

  function submit(event: FormEvent) {
    event.preventDefault()
    if (note.trim() && !change.isPending) send({ status: closed ? 'open' : 'closed', note })
  }

  return (
    <div className="handle">
      {asking ? (
        <form onSubmit={submit}>
          <label htmlFor="incident-note">{closed ? 'Why is it open again?' : 'What happened, and what was done?'}</label>
          <textarea
            id="incident-note"
            rows={4}
            maxLength={2000}
            required
            autoFocus
            value={note}
            onChange={(event) => setNote(event.target.value)}
          />
          <div className="actions">
            <button type="submit" className="primary" aria-disabled={change.isPending}>
              {closed ? 'Reopen incident' : 'Close incident'}
            </button>
            <button type="button" onClick={() => setAsking(false)}>
              Cancel
            </button>
          </div>
        </form>
      ) : active > 0 ? (
        <p>{active === 1
            ? '1 alert is still active. Close it first.'
            : `${active} alerts are still active. Close them first.`}</p>
      ) : (
        <button type="button" className={closed ? undefined : 'primary'} onClick={() => setAsking(true)}>
          {closed ? 'Reopen incident' : 'Close incident'}
        </button>
      )}
      <p role="alert" className="error">
        {change.error && explain(change.error)}
      </p>
      {!closed && !asking && (
        <>
          <form
            onSubmit={(event) => {
              event.preventDefault()
              if (title.trim() && title !== incident.title) send({ title })
            }}
          >
            <label htmlFor="incident-title">Title</label>
            <div className="inline">
              <input
                id="incident-title"
                maxLength={120}
                required
                value={title}
                onChange={(event) => setTitle(event.target.value)}
              />
              <button type="submit" aria-disabled={title === incident.title}>
                Rename
              </button>
            </div>
          </form>
          <label htmlFor="incident-owner">Owner</label>
          <select
            id="incident-owner"
            value={incident.owner_id ?? ''}
            onChange={(event) => send({ owner_id: event.target.value || null })}
          >
            <option value="">Nobody</option>
            {state.people
              .filter((person) => person.role !== 'viewer')
              .map((person) => (
                <option key={person.id} value={person.id}>
                  {person.name}
                </option>
              ))}
          </select>
        </>
      )}
    </div>
  )
}

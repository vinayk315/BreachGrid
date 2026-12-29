import { useState, type FormEvent } from 'react'
import { explain, type Alert, type Incident, type Session } from '../../shared/api/client'
import type { Selection } from '../building/model'
import { useChangeIncident, useOpenIncident } from './incidents'

interface Props {
  alert: Alert
  incidents: Incident[]
  session: Session
  onSelect: (selection: Selection) => void
}

/** Shows the incident an alert belongs to, or offers to put it in one. */
export function AlertIncident({ alert, incidents, session, onSelect }: Props) {
  const open = useOpenIncident(session)
  const change = useChangeIncident(session)
  const [target, setTarget] = useState('new')
  const current = incidents.find((incident) => incident.alert_ids.includes(alert.id))
  const error = open.error ?? change.error

  if (current)
    return (
      <>
        <h3>Incident</h3>
        <button type="button" className="link" onClick={() => onSelect({ type: 'incident', id: current.id })}>
          {current.title}
        </button>
      </>
    )
  if (session.user.role === 'viewer') return null

  function submit(event: FormEvent) {
    event.preventDefault()
    if (open.isPending || change.isPending) return
    const incident = incidents.find((other) => other.id === target)
    if (incident) change.mutate({ incident, change: { add_alerts: [alert.id] } })
    else
      open.mutate(
        { title: alert.title.slice(0, 120), alert_ids: [alert.id] },
        { onSuccess: (created) => onSelect({ type: 'incident', id: created.id }) },
      )
  }

  return (
    <form onSubmit={submit}>
      <h3>Incident</h3>
      <label htmlFor="incident">Handle together with related alerts</label>
      <div className="inline">
        <select id="incident" value={target} onChange={(event) => setTarget(event.target.value)}>
          <option value="new">New incident</option>
          {incidents.map((incident) => (
            <option key={incident.id} value={incident.id}>
              {incident.title}
            </option>
          ))}
        </select>
        <button type="submit">Add</button>
      </div>
      <p role="alert" className="error">
        {error && explain(error)}
      </p>
    </form>
  )
}

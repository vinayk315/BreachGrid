import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api, unwrap, type Alert, type Incident } from '../../shared/api/client'
import { SeverityLabel } from '../../shared/ui/labels'
import { showTime, STATUS_NAMES } from '../../shared/ui/names'
import { byUrgency, roomOf, type Building, type Selection } from '../building/model'

interface Props {
  alerts: Alert[]
  incidents: Incident[]
  building: Building
  selection: Selection
  onSelect: (selection: Selection) => void
}

export function AlertList({ alerts, incidents, building, selection, onSelect }: Props) {
  const [view, setView] = useState<'active' | 'incidents' | 'closed'>('active')
  const closed = useQuery({
    queryKey: ['closed'],
    enabled: view === 'closed',
    queryFn: async () =>
      unwrap(await api.GET('/alerts', { params: { query: { status: ['resolved', 'false_positive'], limit: 100 } } }))
        .items,
  })
  const closedIncidents = useQuery({
    queryKey: ['incident', 'closed'],
    enabled: view === 'incidents',
    queryFn: async () => unwrap(await api.GET('/incidents', { params: { query: { status: 'closed' } } })),
  })
  const shown = { active: [...alerts].sort(byUrgency), incidents: [], closed: closed.data ?? [] }[view]

  return (
    <section className="alerts" aria-labelledby="alerts-title">
      <h2 id="alerts-title">Alerts</h2>
      <div className="switch" role="group" aria-label="Which alerts">
        <button type="button" aria-pressed={view === 'active'} onClick={() => setView('active')}>
          Active {alerts.length}
        </button>
        <button type="button" aria-pressed={view === 'incidents'} onClick={() => setView('incidents')}>
          Incidents {incidents.length}
        </button>
        <button type="button" aria-pressed={view === 'closed'} onClick={() => setView('closed')}>
          Closed
        </button>
      </div>
      {view === 'incidents' && (
        <Incidents open={incidents} closed={closedIncidents.data ?? []} selection={selection} onSelect={onSelect} />
      )}
      {view !== 'incidents' && shown.length === 0 && !(view === 'closed' && closed.isPending) && (
        <p className="muted">
          {closed.error && view === 'closed'
            ? 'Closed alerts could not be loaded.'
            : view === 'active'
              ? 'No active alerts. New ones appear here as they arrive.'
              : 'Nothing has been closed yet.'}
        </p>
      )}
      <ul>
        {shown.map((alert) => {
          const room = roomOf(building, alert.asset_id)
          return (
            <li key={alert.id}>
              <button
                type="button"
                aria-current={selection?.type === 'alert' && selection.id === alert.id}
                data-severity={alert.severity}
                onClick={() => onSelect({ type: 'alert', id: alert.id })}
              >
                <SeverityLabel severity={alert.severity} count={alert.count} />
                <span className="title">{alert.title}</span>
                <span className="muted">
                  {room ? room.space.name : 'Unplaced'}, {alert.reported_host}
                </span>
                <span className="muted">
                  {STATUS_NAMES[alert.status]}, {showTime(alert.last_seen_at)}
                </span>
              </button>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

function Incidents(props: { open: Incident[]; closed: Incident[] } & Pick<Props, 'selection' | 'onSelect'>) {
  const { open, closed, selection, onSelect } = props
  if (open.length + closed.length === 0)
    return <p className="muted">No incidents yet. Open an alert and add it to one, to handle related alerts together.</p>
  return (
    <ul>
      {[...open, ...closed].map((incident) => (
        <li key={incident.id}>
          <button
            type="button"
            aria-current={selection?.type === 'incident' && selection.id === incident.id}
            onClick={() => onSelect({ type: 'incident', id: incident.id })}
          >
            <span className="title">{incident.title}</span>
            <span className="muted">
              {incident.status === 'open' ? 'Open' : 'Closed'},{' '}
              {incident.alert_ids.length === 1 ? '1 alert' : `${incident.alert_ids.length} alerts`}
            </span>
          </button>
        </li>
      ))}
    </ul>
  )
}

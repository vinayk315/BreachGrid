import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api, unwrap, type Alert } from '../../shared/api/client'
import { SeverityLabel } from '../../shared/ui/labels'
import { showTime, STATUS_NAMES } from '../../shared/ui/names'
import { byUrgency, roomOf, type Building, type Selection } from '../building/model'

interface Props {
  alerts: Alert[]
  building: Building
  selection: Selection
  onSelect: (selection: Selection) => void
}

export function AlertList({ alerts, building, selection, onSelect }: Props) {
  const [view, setView] = useState<'active' | 'closed'>('active')
  const closed = useQuery({
    queryKey: ['closed'],
    enabled: view === 'closed',
    queryFn: async () =>
      unwrap(await api.GET('/alerts', { params: { query: { status: ['resolved', 'false_positive'], limit: 100 } } }))
        .items,
  })
  const shown = view === 'active' ? [...alerts].sort(byUrgency) : (closed.data ?? [])

  return (
    <section className="alerts" aria-labelledby="alerts-title">
      <h2 id="alerts-title">Alerts</h2>
      <div className="switch" role="group" aria-label="Which alerts">
        <button type="button" aria-pressed={view === 'active'} onClick={() => setView('active')}>
          Active {alerts.length}
        </button>
        <button type="button" aria-pressed={view === 'closed'} onClick={() => setView('closed')}>
          Closed
        </button>
      </div>
      {shown.length === 0 && !(view === 'closed' && closed.isPending) && (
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

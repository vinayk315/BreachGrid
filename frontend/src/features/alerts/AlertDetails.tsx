import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import {
  api,
  explain,
  unwrap,
  type AlertDetail,
  type Session,
  type State,
  type Status,
} from '../../shared/api/client'
import { SeverityLabel } from '../../shared/ui/labels'
import { History } from '../../shared/ui/History'
import { showTime, STATUS_NAMES } from '../../shared/ui/names'
import { roomOf, type Building, type Selection } from '../building/model'
import { Explanation } from '../assistant/Explanation'
import { AlertIncident } from '../incidents/AlertIncident'
import { isActive } from '../live/state'

interface Action {
  name: string
  status: Status
  note?: string
}

const FALSE_POSITIVE: Action = {
  name: 'Mark as false positive',
  status: 'false_positive',
  note: 'Why is this not a real problem?',
}
const RESOLVE: Action = { name: 'Resolve', status: 'resolved', note: 'What was done to fix it?' }
const REOPEN: Action = { name: 'Reopen', status: 'open', note: 'Why is it open again?' }

/** The moves the server allows from each status. The first is the usual next step. */
const ACTIONS: Record<Status, Action[]> = {
  open: [{ name: 'Take this alert', status: 'acknowledged' }, FALSE_POSITIVE],
  acknowledged: [{ name: 'Start work', status: 'in_progress' }, RESOLVE, FALSE_POSITIVE],
  in_progress: [RESOLVE, FALSE_POSITIVE],
  resolved: [REOPEN],
  false_positive: [REOPEN],
}

interface Props {
  id: string
  building: Building
  state: State
  session: Session
  onSelect: (selection: Selection) => void
}

export function AlertDetails({ id, building, state, session, onSelect }: Props) {
  const { people } = state
  const { data: alert, error } = useQuery({
    queryKey: ['alert', id],
    queryFn: async () => unwrap(await api.GET('/alerts/{id}', { params: { path: { id } } })),
  })
  if (!alert)
    return error ? (
      <p role="alert" className="error">
        {explain(error)}
      </p>
    ) : (
      <p className="muted">Loading</p>
    )

  const room = roomOf(building, alert.asset_id)
  const device = room?.devices.find((other) => other.asset.id === alert.asset_id)?.asset
  const nameOf = (person: string | null) =>
    person === session.user.id ? 'You' : (people.find((other) => other.id === person)?.name ?? 'Nobody')
  const evidence = Object.entries(alert.evidence)

  return (
    <>
      <SeverityLabel severity={alert.severity} />
      <h2>{alert.title}</h2>
      {session.user.role !== 'viewer' && <Handle alert={alert} people={people} session={session} />}
      <dl>
        <dt>Where</dt>
        <dd>
          {room ? (
            <button type="button" className="link" onClick={() => onSelect({ type: 'room', id: room.space.id })}>
              {room.floor.name}, {room.space.name}
            </button>
          ) : (
            'Unplaced: this device is not on the map'
          )}
        </dd>
        <dt>Device</dt>
        <dd>
          {device ? (
            <button type="button" className="link" onClick={() => onSelect({ type: 'asset', id: device.id })}>
              {device.hostname}
            </button>
          ) : (
            alert.reported_host
          )}
        </dd>
        {device?.ip && (
          <>
            <dt>Address</dt>
            <dd>{device.ip}</dd>
          </>
        )}
        <dt>Status</dt>
        <dd>{STATUS_NAMES[alert.status]}</dd>
        {!(isActive(alert) && session.user.role !== 'viewer') && (
          <>
            <dt>Owner</dt>
            <dd>{nameOf(alert.assignee_id)}</dd>
          </>
        )}
        {alert.technique && (
          <>
            <dt>ATT&amp;CK technique</dt>
            <dd>{alert.technique}</dd>
          </>
        )}
        <dt>Seen</dt>
        <dd>
          {alert.count === 1
            ? showTime(alert.last_seen_at)
            : `${alert.count} times, ${showTime(alert.first_seen_at)} to ${showTime(alert.last_seen_at)}`}
        </dd>
      </dl>
      {session.user.role !== 'viewer' && <Explanation alert={alert} session={session} />}
      <AlertIncident alert={alert} incidents={state.incidents} session={session} onSelect={onSelect} />
      {evidence.length > 0 && (
        <>
          <h3>Evidence</h3>
          <dl className="evidence">
            {evidence.map(([name, value]) => (
              <div key={name}>
                <dt>{name}</dt>
                <dd>{typeof value === 'string' ? value : JSON.stringify(value)}</dd>
              </div>
            ))}
          </dl>
        </>
      )}
      <History entries={alert.history} people={people} session={session} />
    </>
  )
}

function Handle({ alert, people, session }: { alert: AlertDetail; people: State['people']; session: Session }) {
  const queries = useQueryClient()
  const [asking, setAsking] = useState<Action | null>(null)
  const [note, setNote] = useState('')
  const change = useMutation({
    mutationFn: async (body: { status?: Status; note?: string; assignee_id?: string | null }) =>
      unwrap(
        await api.PATCH('/alerts/{id}', {
          params: { path: { id: alert.id }, header: { 'X-CSRF-Token': session.csrf_token } },
          body: { version: alert.version, ...body },
        }),
      ),
    onSuccess: () => {
      setAsking(null)
      setNote('')
    },
    // Success or not, show what the server has now.
    onSettled: () => queries.invalidateQueries({ queryKey: ['alert', alert.id] }),
  })
  const actions = ACTIONS[alert.status]
  // Someone else may have moved the alert while the question was open.
  const question = asking && actions.includes(asking) ? asking : null

  function act(action: Action) {
    if (change.isPending) return
    if (action.note) setAsking(action)
    else
      change.mutate({
        status: action.status,
        ...(action.status === 'acknowledged' && { assignee_id: session.user.id }),
      })
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    if (question && note.trim() && !change.isPending) change.mutate({ status: question.status, note })
  }

  return (
    <div className="handle">
      {question ? (
        <form onSubmit={submit}>
          <label htmlFor="note">{question.note}</label>
          <textarea
            id="note"
            rows={3}
            maxLength={2000}
            required
            autoFocus
            value={note}
            onChange={(event) => setNote(event.target.value)}
          />
          <div className="actions">
            <button type="submit" className="primary" aria-disabled={change.isPending}>
              {question.name}
            </button>
            <button type="button" onClick={() => setAsking(null)}>
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <div className="actions">
          {actions.map((action, index) => (
            <button
              key={action.name}
              type="button"
              className={index === 0 ? 'primary' : undefined}
              aria-disabled={change.isPending}
              onClick={() => act(action)}
            >
              {action.name}
            </button>
          ))}
        </div>
      )}
      <p role="alert" className="error">
        {change.error && explain(change.error)}
      </p>
      {isActive(alert) && !question && (
        <div className="assign">
          <label htmlFor="assignee">Owner</label>
          <select
            id="assignee"
            value={alert.assignee_id ?? ''}
            onChange={(event) => change.mutate({ assignee_id: event.target.value || null })}
          >
            <option value="">Nobody</option>
            {people
              .filter((person) => person.role !== 'viewer')
              .map((person) => (
                <option key={person.id} value={person.id}>
                  {person.name}
                </option>
              ))}
          </select>
        </div>
      )}
    </div>
  )
}

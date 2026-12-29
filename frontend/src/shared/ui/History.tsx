import type { AuditEntry, Person, Session, Status } from '../api/client'
import { showTime, STATUS_NAMES } from './names'

interface Props {
  entries: AuditEntry[]
  people: Person[]
  session: Session
  /** Names of the things in the timeline, when it covers more than one. */
  titles?: Map<string, string>
}

export function History({ entries, people, session, titles }: Props) {
  return (
    <>
      <h3>History</h3>
      <ol className="history">
        {entries.map((entry) => (
          <li key={entry.seq}>
            <time dateTime={entry.at}>{showTime(entry.at)}</time>
            <span>{tell(entry, people, session)}</span>
            {titles?.has(entry.subject) && <span className="muted">{titles.get(entry.subject)}</span>}
            {typeof entry.detail.note === 'string' && <q>{entry.detail.note}</q>}
          </li>
        ))}
      </ol>
    </>
  )
}

function tell(entry: AuditEntry, people: Person[], session: Session): string {
  if (entry.action === 'alert.received') return 'Alert received'
  if (entry.action === 'alert.placed') return 'Matched to a device'
  if (entry.action === 'assistant.asked') return 'The AI analyst was asked to explain it'
  const nameOf = (id: unknown) =>
    id === session.user.id ? 'you' : (people.find((person) => person.id === id)?.name ?? 'the system')
  const { to, status, title, owner_id: owner, assignee = owner, add_alerts: added, remove_alerts: removed } = entry.detail
  const parts: string[] = []
  if (entry.action === 'incident.opened') parts.push('opened the incident')
  if (typeof to === 'string') parts.push(`set it to ${STATUS_NAMES[to as Status].toLowerCase()}`)
  if (status === 'open') parts.push('reopened the incident')
  if (status === 'closed') parts.push('closed the incident')
  if (assignee === null) parts.push('removed the owner')
  if (typeof assignee === 'string') parts.push(assignee === entry.actor ? 'took it' : `gave it to ${nameOf(assignee)}`)
  if (entry.action === 'incident.changed' && typeof title === 'string') parts.push('renamed it')
  if (Array.isArray(added)) parts.push(added.length === 1 ? 'added an alert' : `added ${added.length} alerts`)
  if (Array.isArray(removed)) parts.push(removed.length === 1 ? 'removed an alert' : `removed ${removed.length} alerts`)
  const sentence = `${nameOf(entry.actor)} ${parts.join(' and ') || 'added a note'}`
  return sentence.charAt(0).toUpperCase() + sentence.slice(1)
}

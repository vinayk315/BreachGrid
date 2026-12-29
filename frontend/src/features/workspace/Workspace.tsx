import { useMutation } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { api, explain, unwrap, type Alert, type Session, type State } from '../../shared/api/client'
import { SEVERITY_NAMES } from '../../shared/ui/names'
import { Activity } from '../activity/Activity'
import { AlertDetails } from '../alerts/AlertDetails'
import { AlertList } from '../alerts/AlertList'
import { BuildingView } from '../building/BuildingView'
import { AssetDetails, RoomDetails } from '../building/Details'
import { describeBuilding, roomOf, selectedRoom, type Building, type Selection } from '../building/model'
import { RoomTable } from '../building/RoomTable'
import { BuildingEditor } from '../editor/BuildingEditor'
import { StartBuilding } from '../editor/StartBuilding'
import { IncidentDetails } from '../incidents/IncidentDetails'
import { useLiveState } from '../live/useLiveState'
import { useSignOut } from '../session/session'

/** The simulation runs only in the sample office, never in a real building. */
const SAMPLE_BUILDING = '019b0000-0000-7000-8000-0000000000de'
const ROLES = { viewer: 'Viewer', analyst: 'Analyst', admin: 'Administrator' } as const

export function Workspace({ session }: { session: Session }) {
  const { data: state, error, refetch, stale } = useLiveState()
  const signOut = useSignOut(session)
  const simulation = useMutation({
    mutationFn: async () =>
      unwrap(await api.POST('/demo', { params: { header: { 'X-CSRF-Token': session.csrf_token } } })),
  })
  const building = state && describeBuilding(state)
  const admin = session.user.role === 'admin'
  const failure = signOut.error ?? simulation.error

  return (
    <div className="app">
      <header>
        <h1>{building ? building.name : 'SENTINEL-X'}</h1>
        {building && <Summary building={building} />}
        <span className="person">
          {session.user.name}, {ROLES[session.user.role]}
        </span>
        {building && admin && building.id === SAMPLE_BUILDING && (
          <button type="button" aria-disabled={simulation.isPending} onClick={() => simulation.mutate()}>
            Run simulation
          </button>
        )}
        <button type="button" onClick={() => signOut.mutate()}>
          Sign out
        </button>
      </header>
      {stale && (
        <p role="alert" className="banner">
          Connection lost. What you see may be out of date.
        </p>
      )}
      {failure && (
        <p role="alert" className="banner">
          {explain(failure)}{' '}
          <button
            type="button"
            onClick={() => {
              signOut.reset()
              simulation.reset()
            }}
          >
            Dismiss
          </button>
        </p>
      )}
      {state && building ? (
        <Floors state={state} building={building} session={session} stale={stale} />
      ) : (
        <main className="message">
          {state ? (
            <Empty session={session} pending={simulation.isPending} onStart={() => simulation.mutate()} />
          ) : error ? (
            <>
              <h2>The building could not be loaded</h2>
              <p role="alert">{explain(error)}</p>
              <button type="button" className="primary" onClick={() => void refetch()}>
                Try again
              </button>
            </>
          ) : (
            <p className="muted">Loading the building</p>
          )}
        </main>
      )}
    </div>
  )
}

function Summary({ building }: { building: Building }) {
  const rooms = building.rooms.filter((room) => room.severity).length
  return (
    <span className="summary">
      {rooms === 0 ? 'All rooms are clear' : `${rooms} ${rooms === 1 ? 'room needs' : 'rooms need'} attention`}
    </span>
  )
}

function Empty({ session, pending, onStart }: { session: Session; pending: boolean; onStart: () => void }) {
  return (
    <>
      <h2>There is no building yet</h2>
      {session.user.role === 'admin' ? (
        <>
          <p className="muted">
            Load a sample office with 8 rooms and 10 devices, then watch a simulated break-in move through it. It takes
            about 35 seconds. Nothing on your network is touched.
          </p>
          <button type="button" className="primary" aria-disabled={pending} onClick={onStart}>
            Load the sample office
          </button>
          <StartBuilding session={session} />
        </>
      ) : (
        <p className="muted">Ask an administrator to set one up.</p>
      )}
    </>
  )
}

type View = '3d' | 'table' | 'edit' | 'activity'

function Floors(props: { state: State; building: Building; session: Session; stale: boolean }) {
  const { state, building, session, stale } = props
  const [selection, setSelection] = useState<Selection>(null)
  const [view, setView] = useState<View>('3d')
  const views: [View, string][] = [
    ['3d', '3D view'],
    ['table', 'Table'],
  ]
  if (session.user.role === 'admin') views.push(['edit', 'Edit'], ['activity', 'Activity'])

  const shared = {
    building,
    selection,
    onSelect: setSelection,
    focus: selectedRoom(building, state, selection),
    dimmed: stale,
  }
  const details = describeSelection(state, building, session, selection, setSelection)

  return (
    <main className="floor" data-details={details !== null}>
      <Announcer alerts={state.alerts} building={building} />
      <AlertList alerts={state.alerts} incidents={state.incidents} building={building} selection={selection} onSelect={setSelection} />
      <section className="building" aria-label="Building">
        <div className="switch" role="group" aria-label="View">
          {views.map(([name, label]) => (
            <button key={name} type="button" aria-pressed={view === name} onClick={() => setView(name)}>
              {label}
            </button>
          ))}
        </div>
        {view === '3d' && <BuildingView {...shared} />}
        {view === 'table' && <RoomTable {...shared} />}
        {view === 'edit' && <BuildingEditor state={state} building={building} session={session} />}
        {view === 'activity' && <Activity session={session} people={state.people} />}
      </section>
      {details && (
        <aside aria-label="Details">
          <button type="button" className="close" onClick={() => setSelection(null)}>
            Close
          </button>
          {details}
        </aside>
      )}
    </main>
  )
}

function describeSelection(
  state: State,
  building: Building,
  session: Session,
  selection: Selection,
  onSelect: (selection: Selection) => void,
): ReactNode {
  if (selection?.type === 'alert')
    return (
      <AlertDetails
        key={selection.id}
        id={selection.id}
        building={building}
        state={state}
        session={session}
        onSelect={onSelect}
      />
    )
  if (selection?.type === 'incident')
    return (
      <IncidentDetails
        key={selection.id}
        id={selection.id}
        building={building}
        state={state}
        session={session}
        onSelect={onSelect}
      />
    )
  if (selection?.type === 'room') {
    const room = building.rooms.find((other) => other.space.id === selection.id)
    return room ? <RoomDetails room={room} onSelect={onSelect} /> : null
  }
  if (selection?.type === 'asset') {
    const devices = [...building.rooms.flatMap((room) => room.devices), ...building.loose]
    const device = devices.find((other) => other.asset.id === selection.id)
    return device ? (
      <AssetDetails
        key={selection.id}
        device={device}
        room={roomOf(building, selection.id)}
        building={building}
        session={session}
        onSelect={onSelect}
      />
    ) : null
  }
  return null
}

/** Tells screen reader users about the newest alert. */
function Announcer({ alerts, building }: { alerts: Alert[]; building: Building }) {
  const newest = alerts.reduce<Alert | null>((last, alert) => (!last || alert.id > last.id ? alert : last), null)
  return (
    <p className="visually-hidden" aria-live="polite">
      {newest &&
        `${SEVERITY_NAMES[newest.severity]} alert in ${
          roomOf(building, newest.asset_id)?.space.name ?? 'an unknown place'
        }: ${newest.title}`}
    </p>
  )
}

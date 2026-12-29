import { useState, type FormEvent } from 'react'
import { explain, type Asset, type Session, type Space, type State } from '../../shared/api/client'
import { KIND_NAMES } from '../../shared/ui/names'
import type { Building } from '../building/model'
import { freePlace, useEditing } from './editing'
import { FloorPlan } from './FloorPlan'
import { ImportDevices } from './ImportDevices'
import { Metres } from './StartBuilding'

const NEW_ROOM = { x: 4, y: 3, z: 4 }

function unusedName(word: string, taken: string[]): string {
  for (let number = 1; ; number++) {
    const name = `${word} ${number}`
    if (!taken.some((other) => other.toLowerCase() === name.toLowerCase())) return name
  }
}

export function BuildingEditor(props: { state: State; building: Building; session: Session }) {
  const { building, session } = props
  const editing = useEditing(session)
  const { add, change, remove } = editing
  const [floorId, setFloorId] = useState<string | null>(null)
  const [chosen, setChosen] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const floor = building.floors.find((space) => space.id === floorId) ?? building.floors[0]
  const rooms = building.rooms.filter((room) => room.floor.id === floor?.id)
  const room = rooms.find((other) => other.space.id === chosen)
  const result = { onSuccess: () => setMessage(null), onError: (error: Error) => setMessage(explain(error)) }

  function addRoom() {
    if (!floor) return
    const position = freePlace(
      floor.size,
      rooms.map((other) => other.space),
      NEW_ROOM,
    )
    if (!position) {
      setMessage('There is no free space of 4 by 4 metres on this floor. Make a room smaller first.')
      return
    }
    const name = unusedName(
      'Room',
      rooms.map((other) => other.space.name),
    )
    add.mutate(
      { kind: 'room', parent_id: floor.id, name, position, size: NEW_ROOM },
      {
        ...result,
        onSuccess: (created) => {
          setMessage(null)
          setChosen(created.id)
        },
      },
    )
  }

  function addFloor() {
    const size = floor?.size ?? { x: 20, y: 3, z: 12 }
    const name = unusedName(
      'Floor',
      building.floors.map((space) => space.name),
    )
    add.mutate(
      { kind: 'floor', parent_id: building.id, name, size },
      {
        ...result,
        onSuccess: (created) => {
          setMessage(null)
          setFloorId(created.id)
        },
      },
    )
  }

  return (
    <section className="editor" aria-label="Edit the building">
      <div className="tools">
        <div className="switch" role="group" aria-label="Floor to edit">
          {building.floors.map((space) => (
            <button
              key={space.id}
              type="button"
              aria-pressed={space.id === floor?.id}
              onClick={() => {
                setFloorId(space.id)
                setChosen(null)
              }}
            >
              {space.name}
            </button>
          ))}
        </div>
        <button type="button" onClick={addFloor}>
          Add floor
        </button>
        {floor && (
          <button type="button" onClick={addRoom}>
            Add room
          </button>
        )}
      </div>
      <p role="alert" className="error">
        {message}
      </p>
      {floor && (
        <FloorPlan
          floor={floor}
          rooms={rooms}
          chosen={chosen}
          onChoose={setChosen}
          onChange={(edit) => change.mutate(edit, result)}
        />
      )}
      <div className="forms">
        {floor && (
          <div>
            <h3>Rooms on {floor.name}</h3>
            {rooms.length === 0 && <p className="muted">None yet.</p>}
            <ul className="plain">
              {rooms.map(({ space }) => (
                <li key={space.id}>
                  <button type="button" className="link" onClick={() => setChosen(space.id)}>
                    {space.name}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
        {(room?.space ?? floor) && (
          <SpaceForm
            // Start again from the server's values after every change.
            key={JSON.stringify(room?.space ?? floor)}
            space={(room?.space ?? floor) as Space}
            onSave={(edit) => change.mutate(edit, result)}
            onRemove={(id) => {
              setChosen(null)
              remove.mutate(id, result)
            }}
          />
        )}
        <AddDevice building={building} session={session} />
        <ImportDevices session={session} />
        <RemoveBuilding building={building} onRemove={() => remove.mutate(building.id, result)} />
      </div>
    </section>
  )
}

function SpaceForm(props: {
  space: Space
  onSave: (change: { id: string; name: string; position?: Space['position']; size: Space['size'] }) => void
  onRemove: (id: string) => void
}) {
  const { space, onSave, onRemove } = props
  const [name, setName] = useState(space.name)
  const [size, setSize] = useState(space.size)
  const [position, setPosition] = useState(space.position)
  const [sure, setSure] = useState(false)
  const isRoom = space.kind === 'room'

  function submit(event: FormEvent) {
    event.preventDefault()
    onSave({ id: space.id, name, size, ...(isRoom && { position }) })
  }

  return (
    <form onSubmit={submit}>
      <h3>{isRoom ? 'Selected room' : 'This floor'}</h3>
      <label htmlFor="space-name">Name</label>
      <input id="space-name" required maxLength={80} value={name} onChange={(event) => setName(event.target.value)} />
      <div className="pair">
        <Metres label="Width" value={size.x} onChange={(x) => setSize({ ...size, x })} />
        <Metres label="Depth" value={size.z} onChange={(z) => setSize({ ...size, z })} />
        {isRoom && (
          <>
            <Metres label="From the left" min={0} value={position.x} onChange={(x) => setPosition({ ...position, x })} />
            <Metres label="From the back" min={0} value={position.z} onChange={(z) => setPosition({ ...position, z })} />
          </>
        )}
      </div>
      <div className="actions">
        <button type="submit" className="primary">
          Save
        </button>
        <button type="button" onClick={() => (sure ? onRemove(space.id) : setSure(true))}>
          {sure ? 'Yes, remove it' : isRoom ? 'Remove room' : 'Remove floor'}
        </button>
      </div>
      {sure && (
        <p>{isRoom ? 'Its devices' : 'Its rooms are removed too. Their devices'} are kept, without a room.</p>
      )}
    </form>
  )
}

function AddDevice({ building, session }: { building: Building; session: Session }) {
  const { addDevice } = useEditing(session)
  const [hostname, setHostname] = useState('')
  const [ip, setIp] = useState('')
  const [kind, setKind] = useState<Asset['kind']>('workstation')
  const [room, setRoom] = useState('')

  function submit(event: FormEvent) {
    event.preventDefault()
    if (addDevice.isPending) return
    addDevice.mutate(
      { hostname, ip: ip.trim() || null, kind, room_id: room || null },
      {
        onSuccess: () => {
          setHostname('')
          setIp('')
        },
      },
    )
  }

  return (
    <form onSubmit={submit}>
      <h3>Add a device</h3>
      <label htmlFor="device-hostname">Hostname</label>
      <input
        id="device-hostname"
        required
        maxLength={253}
        value={hostname}
        onChange={(event) => setHostname(event.target.value)}
      />
      <label htmlFor="device-ip">IP address (optional)</label>
      <input id="device-ip" value={ip} onChange={(event) => setIp(event.target.value)} />
      <label htmlFor="device-kind">Kind</label>
      <select id="device-kind" value={kind} onChange={(event) => setKind(event.target.value as Asset['kind'])}>
        {Object.entries(KIND_NAMES).map(([value, label]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </select>
      <label htmlFor="device-room">Place it in</label>
      <select id="device-room" value={room} onChange={(event) => setRoom(event.target.value)}>
        <option value="">Not in a room</option>
        {building.rooms.map(({ space, floor }) => (
          <option key={space.id} value={space.id}>
            {floor.name}, {space.name}
          </option>
        ))}
      </select>
      <div className="actions">
        <button type="submit">Add device</button>
      </div>
      <p role="alert" className="error">
        {addDevice.error && explain(addDevice.error)}
      </p>
      <p role="status">{addDevice.data && `${addDevice.data.hostname} was added.`}</p>
    </form>
  )
}

function RemoveBuilding({ building, onRemove }: { building: Building; onRemove: () => void }) {
  const [typed, setTyped] = useState('')
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        if (typed === building.name) onRemove()
      }}
    >
      <h3>Remove the building</h3>
      <p className="muted">This removes every floor and room, and cannot be undone. Alerts are kept.</p>
      <label htmlFor="building-confirm">Type {building.name} to confirm</label>
      <input id="building-confirm" value={typed} onChange={(event) => setTyped(event.target.value)} />
      <div className="actions">
        <button type="submit" aria-disabled={typed !== building.name}>
          Remove building
        </button>
      </div>
    </form>
  )
}

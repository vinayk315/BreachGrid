import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { api, explain, unwrap, type Alert, type Asset, type Session } from '../../shared/api/client'
import { SeverityLabel } from '../../shared/ui/labels'
import { CRITICALITY_NAMES, KIND_NAMES } from '../../shared/ui/names'
import type { Building, Device, Room, Selection } from './model'

type Select = (selection: Selection) => void

function AlertLinks({ alerts, onSelect }: { alerts: Alert[]; onSelect: Select }) {
  if (alerts.length === 0) return <p className="muted">No active alerts.</p>
  return (
    <ul className="plain">
      {alerts.map((alert) => (
        <li key={alert.id}>
          <SeverityLabel severity={alert.severity} />
          <button type="button" className="link" onClick={() => onSelect({ type: 'alert', id: alert.id })}>
            {alert.title}
          </button>
        </li>
      ))}
    </ul>
  )
}

export function RoomDetails({ room, onSelect }: { room: Room; onSelect: Select }) {
  return (
    <>
      <h2>{room.space.name}</h2>
      <p className="muted">{room.floor.name}</p>
      <h3>Active alerts</h3>
      <AlertLinks alerts={room.alerts} onSelect={onSelect} />
      <h3>Devices</h3>
      {room.devices.length === 0 && <p className="muted">No devices are placed here.</p>}
      <ul className="plain">
        {room.devices.map(({ asset }) => (
          <li key={asset.id}>
            <button type="button" className="link" onClick={() => onSelect({ type: 'asset', id: asset.id })}>
              {asset.hostname}
            </button>
            <span className="muted"> {KIND_NAMES[asset.kind]}</span>
          </li>
        ))}
      </ul>
    </>
  )
}

export function AssetDetails(props: {
  device: Device
  room: Room | undefined
  building: Building
  session: Session
  onSelect: Select
}) {
  const { device, room, building, session, onSelect } = props
  const { asset } = device
  return (
    <>
      <h2>{asset.hostname}</h2>
      <dl>
        <dt>Where</dt>
        <dd>
          {room ? (
            <button type="button" className="link" onClick={() => onSelect({ type: 'room', id: room.space.id })}>
              {room.floor.name}, {room.space.name}
            </button>
          ) : (
            'Not in a room'
          )}
        </dd>
        <dt>Kind</dt>
        <dd>{KIND_NAMES[asset.kind]}</dd>
        <dt>Address</dt>
        <dd>{asset.ip ?? 'None'}</dd>
        <dt>Importance</dt>
        <dd>{CRITICALITY_NAMES[asset.criticality]}</dd>
        <dt>Owner</dt>
        <dd>{asset.owner ?? 'None'}</dd>
      </dl>
      <h3>Active alerts</h3>
      <AlertLinks alerts={device.alerts} onSelect={onSelect} />
      {session.user.role === 'admin' && (
        // A new version means the values changed on the server, so start again from them.
        <EditAsset key={asset.version} asset={asset} building={building} session={session} />
      )}
    </>
  )
}

function EditAsset({ asset, building, session }: { asset: Asset; building: Building; session: Session }) {
  const [room, setRoom] = useState(asset.room_id ?? '')
  const [owner, setOwner] = useState(asset.owner ?? '')
  const [criticality, setCriticality] = useState(asset.criticality)
  const changed = room !== (asset.room_id ?? '') || owner !== (asset.owner ?? '') || criticality !== asset.criticality
  const save = useMutation({
    mutationFn: async () =>
      unwrap(
        await api.PATCH('/assets/{id}', {
          params: { path: { id: asset.id }, header: { 'X-CSRF-Token': session.csrf_token } },
          body: { version: asset.version, room_id: room || null, owner: owner.trim() || null, criticality },
        }),
      ),
  })

  function submit(event: FormEvent) {
    event.preventDefault()
    if (changed && !save.isPending) save.mutate()
  }

  return (
    <form onSubmit={submit}>
      <h3>Edit device</h3>
      <label htmlFor="asset-room">Room</label>
      <select id="asset-room" value={room} onChange={(event) => setRoom(event.target.value)}>
        <option value="">Not in a room</option>
        {building.floors.map((floor) => (
          <optgroup key={floor.id} label={floor.name}>
            {building.rooms
              .filter((other) => other.floor.id === floor.id)
              .map((other) => (
                <option key={other.space.id} value={other.space.id}>
                  {other.space.name}
                </option>
              ))}
          </optgroup>
        ))}
      </select>
      <label htmlFor="asset-importance">Importance</label>
      <select
        id="asset-importance"
        value={criticality}
        onChange={(event) => setCriticality(Number(event.target.value))}
      >
        {[1, 2, 3, 4].map((level) => (
          <option key={level} value={level}>
            {CRITICALITY_NAMES[level]}
          </option>
        ))}
      </select>
      <label htmlFor="asset-owner">Owner</label>
      <input id="asset-owner" maxLength={80} value={owner} onChange={(event) => setOwner(event.target.value)} />
      <button type="submit" aria-disabled={!changed || save.isPending}>
        Save changes
      </button>
      <p role="alert" className="error">
        {save.error && explain(save.error)}
      </p>
    </form>
  )
}

import { SeverityLabel } from '../../shared/ui/labels'
import type { Building, Device, Selection } from './model'

interface Props {
  building: Building
  onSelect: (selection: Selection) => void
}

/** The same building as text, for keyboards, screen readers and computers without 3D. */
export function RoomTable({ building, onSelect }: Props) {
  const devices = (list: Device[]) =>
    list.length === 0 ? (
      <span className="muted">None</span>
    ) : (
      list.map(({ asset }) => (
        <button key={asset.id} type="button" className="link" onClick={() => onSelect({ type: 'asset', id: asset.id })}>
          {asset.hostname}
        </button>
      ))
    )
  return (
    <div className="table-scroll" tabIndex={0} role="region" aria-label="Rooms">
      <table className="rooms">
        <thead>
          <tr>
            <th scope="col">Room</th>
            <th scope="col">Floor</th>
            <th scope="col">Worst alert</th>
            <th scope="col">Devices</th>
          </tr>
        </thead>
        <tbody>
          {building.rooms.map((room) => (
            <tr key={room.space.id}>
              <th scope="row">
                <button type="button" className="link" onClick={() => onSelect({ type: 'room', id: room.space.id })}>
                  {room.space.name}
                </button>
              </th>
              <td>{room.floor.name}</td>
              <td>{room.severity ? <SeverityLabel severity={room.severity} /> : <span className="muted">None</span>}</td>
              <td className="wrap">{devices(room.devices)}</td>
            </tr>
          ))}
          {building.loose.length > 0 && (
            <tr>
              <th scope="row">Not in a room</th>
              <td />
              <td />
              <td className="wrap">{devices(building.loose)}</td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  )
}

import type { Alert, Asset, Severity, Space, State } from '../../shared/api/client'

export const SEVERITIES: Severity[] = ['low', 'medium', 'high', 'critical']

export function rank(severity: Severity): number {
  return SEVERITIES.indexOf(severity)
}

/** Worst first, then the most recent. */
export function byUrgency(a: Alert, b: Alert): number {
  return rank(b.severity) - rank(a.severity) || b.last_seen_at.localeCompare(a.last_seen_at)
}

export interface Device {
  asset: Asset
  alerts: Alert[]
}

export interface Room {
  space: Space
  floor: Space
  devices: Device[]
  alerts: Alert[]
  /** The worst active alert. Never stored anywhere: it is always calculated from the alerts. */
  severity: Severity | null
}

export interface Building {
  id: string
  name: string
  floors: Space[]
  rooms: Room[]
  /** Devices that are not in a room. */
  loose: Device[]
}

export function describeBuilding(state: State): Building | null {
  const root = state.spaces.find((space) => space.kind === 'building')
  if (!root) return null
  const devices = state.assets.map((asset) => ({
    asset,
    alerts: state.alerts.filter((alert) => alert.asset_id === asset.id).sort(byUrgency),
  }))
  const floors = state.spaces
    .filter((space) => space.kind === 'floor')
    .sort((a, b) => a.position.y - b.position.y)
  const rooms = floors.flatMap((floor) =>
    state.spaces
      .filter((space) => space.kind === 'room' && space.parent_id === floor.id)
      .map((space) => {
        const inside = devices
          .filter((device) => device.asset.room_id === space.id)
          .sort((a, b) => a.asset.hostname.localeCompare(b.asset.hostname))
        const alerts = inside.flatMap((device) => device.alerts).sort(byUrgency)
        return { space, floor, devices: inside, alerts, severity: alerts[0]?.severity ?? null }
      }),
  )
  return { id: root.id, name: root.name, floors, rooms, loose: devices.filter((device) => !device.asset.room_id) }
}

export function roomOf(building: Building, assetId: string | null): Room | undefined {
  return building.rooms.find((room) => room.devices.some((device) => device.asset.id === assetId))
}

export type Selection = { type: 'alert' | 'room' | 'asset' | 'incident'; id: string } | null

export function selectedRoom(building: Building, state: State, selection: Selection): Room | undefined {
  if (!selection || selection.type === 'incident') return undefined
  if (selection.type === 'room') return building.rooms.find((room) => room.space.id === selection.id)
  const asset =
    selection.type === 'asset'
      ? selection.id
      : (state.alerts.find((alert) => alert.id === selection.id)?.asset_id ?? null)
  return roomOf(building, asset)
}

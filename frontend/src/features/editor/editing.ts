import { useMutation } from '@tanstack/react-query'
import { api, unwrap, type Asset, type Session, type Space } from '../../shared/api/client'

type Size = Space['size']
export interface NewRoom {
  kind: Space['kind']
  parent_id?: string | null
  name: string
  position?: Space['position']
  size: Size
}
export interface SpaceChange {
  name?: string
  position?: Space['position']
  size?: Size
}
export type NewDevice = Pick<Asset, 'hostname' | 'kind' | 'ip' | 'room_id'>

/** Every change goes to the server first. The live stream then reloads the building on all screens. */
export function useEditing(session: Session) {
  const header = { 'X-CSRF-Token': session.csrf_token }
  return {
    add: useMutation({
      mutationFn: async (body: NewRoom) => unwrap(await api.POST('/spaces', { params: { header }, body })),
    }),
    change: useMutation({
      mutationFn: async ({ id, ...body }: SpaceChange & { id: string }) =>
        unwrap(await api.PATCH('/spaces/{id}', { params: { header, path: { id } }, body })),
    }),
    remove: useMutation({
      mutationFn: async (id: string) => unwrap(await api.DELETE('/spaces/{id}', { params: { header, path: { id } } })),
    }),
    addDevice: useMutation({
      mutationFn: async (body: NewDevice) =>
        unwrap(await api.POST('/assets', { params: { header }, body: { ...body, criticality: 2 } })),
    }),
    importDevices: useMutation({
      mutationFn: async (body: { csv: string; apply: boolean }) =>
        unwrap(await api.POST('/assets/import', { params: { header }, body })),
    }),
  }
}

/** The first free place for a room of this size, looking along each wall in turn. */
export function freePlace(floor: Size, rooms: Space[], size: Size): Space['position'] | null {
  for (let z = 0; z + size.z <= floor.z; z += 0.5)
    for (let x = 0; x + size.x <= floor.x; x += 0.5) {
      const blocked = rooms.some(
        (room) =>
          x < room.position.x + room.size.x &&
          room.position.x < x + size.x &&
          z < room.position.z + room.size.z &&
          room.position.z < z + size.z,
      )
      if (!blocked) return { x, y: 0, z }
    }
  return null
}

export function snap(value: number, low: number, high: number): number {
  return Math.min(high, Math.max(low, Math.round(value * 2) / 2))
}

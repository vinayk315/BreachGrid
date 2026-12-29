import { expect, test } from 'vitest'
import type { Alert, Asset, Severity, Space, State } from '../../shared/api/client'
import { byUrgency, describeBuilding, roomOf, selectedRoom } from '../building/model'
import { applyAlert, applyAsset } from './state'

function alert(id: string, severity: Severity, changes: Partial<Alert> = {}): Alert {
  return {
    id,
    asset_id: 'server',
    reported_host: 'srv',
    rule: 'r',
    title: 't',
    severity,
    technique: null,
    status: 'open',
    assignee_id: null,
    count: 1,
    first_seen_at: '2026-01-01T00:00:00Z',
    last_seen_at: '2026-01-01T00:00:00Z',
    version: 1,
    ...changes,
  }
}

function space(id: string, kind: Space['kind'], parent_id: string | null, y = 0): Space {
  return { id, kind, parent_id, name: id, position: { x: 0, y, z: 0 }, size: { x: 5, y: 3, z: 5 } }
}

const SERVER: Asset = {
  id: 'server',
  room_id: 'room-1',
  hostname: 'srv',
  ip: null,
  kind: 'server',
  criticality: 4,
  owner: null,
  position: { x: 1, y: 0, z: 1 },
  version: 1,
}

const EMPTY: State = {
  cursor: 'e-0',
  spaces: [
    space('floor-2', 'floor', 'b', 4),
    space('b', 'building', null),
    space('floor-1', 'floor', 'b', 0),
    space('room-1', 'room', 'floor-1'),
    space('room-2', 'room', 'floor-2'),
  ],
  assets: [SERVER],
  alerts: [],
  incidents: [],
  people: [],
}

function roomSeverity(state: State) {
  return describeBuilding(state)?.rooms.find((room) => room.space.id === 'room-1')?.severity
}

test('R5: a room shows its worst active alert and clears when the last one closes', () => {
  let state = applyAlert(EMPTY, alert('1', 'high'), 'e-1')
  expect(roomSeverity(state)).toBe('high')
  state = applyAlert(state, alert('2', 'critical'), 'e-2')
  expect(roomSeverity(state)).toBe('critical')
  state = applyAlert(state, alert('2', 'critical', { status: 'resolved', version: 2 }), 'e-3')
  expect(roomSeverity(state)).toBe('high')
  state = applyAlert(state, alert('1', 'high', { status: 'false_positive', version: 2 }), 'e-4')
  expect(roomSeverity(state)).toBeNull()
  expect(state.cursor).toBe('e-4')
})

test('an older change never replaces a newer one', () => {
  const state = applyAlert(EMPTY, alert('1', 'high', { version: 3 }), 'e-1')
  expect(applyAlert(state, alert('1', 'low', { version: 2 }), 'e-2').alerts[0]?.severity).toBe('high')
  const moved = applyAsset(EMPTY, { ...SERVER, room_id: 'room-2', version: 3 }, 'e-1')
  expect(applyAsset(moved, { ...SERVER, version: 2 }, 'e-2').assets[0]?.room_id).toBe('room-2')
})

test('moving a device moves its alerts with it', () => {
  const state = applyAsset(
    applyAlert(EMPTY, alert('1', 'high'), 'e-1'),
    { ...SERVER, room_id: 'room-2', version: 2 },
    'e-2',
  )
  expect(roomSeverity(state)).toBeNull()
  expect(describeBuilding(state)?.rooms.find((room) => room.space.id === 'room-2')?.severity).toBe('high')
})

test('R7: an alert without a device belongs to no room', () => {
  const state = applyAlert(EMPTY, alert('1', 'critical', { asset_id: null }), 'e-1')
  const building = describeBuilding(state)
  expect(building?.rooms.every((room) => room.severity === null)).toBe(true)
  expect(building && roomOf(building, null)).toBeUndefined()
  expect(building && selectedRoom(building, state, { type: 'alert', id: '1' })).toBeUndefined()
})

test('floors are ordered from the ground up, and there may be no building', () => {
  expect(describeBuilding(EMPTY)?.floors.map((floor) => floor.id)).toEqual(['floor-1', 'floor-2'])
  expect(describeBuilding({ ...EMPTY, spaces: [] })).toBeNull()
})

test('the list puts the worst first, then the newest', () => {
  const later = { last_seen_at: '2026-01-02T00:00:00Z' }
  const list = [alert('a', 'low'), alert('b', 'high'), alert('c', 'high', later), alert('d', 'critical')]
  expect(list.sort(byUrgency).map((item) => item.id)).toEqual(['d', 'c', 'b', 'a'])
})

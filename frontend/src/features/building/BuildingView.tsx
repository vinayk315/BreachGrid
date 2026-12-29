import { Component, lazy, Suspense, useState, type ReactNode } from 'react'
import type { Building, Room, Selection } from './model'
import { RoomTable } from './RoomTable'

const Building3D = lazy(() => import('./Building3D'))

function canDraw3D(): boolean {
  try {
    return document.createElement('canvas').getContext('webgl2') !== null
  } catch {
    return false
  }
}

/** Shows the fallback when the 3D view fails. Everything can be done without it. */
class Fallback extends Component<{ fallback: ReactNode; children: ReactNode }, { failed: boolean }> {
  override state = { failed: false }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  override render() {
    return this.state.failed ? this.props.fallback : this.props.children
  }
}

interface Props {
  building: Building
  selection: Selection
  focus: Room | undefined
  dimmed: boolean
  onSelect: (selection: Selection) => void
}

export function BuildingView(props: Props) {
  const { building, focus } = props
  const [supported] = useState(canDraw3D)
  const [floor, setFloor] = useState<string | null>(null)
  // Show only the floor of the selected room, so nothing stands in front of it.
  const shown = focus ? focus.floor.id : floor

  const table = (
    <>
      <p className="notice">This browser cannot show the 3D view. Everything is available in this table.</p>
      <RoomTable {...props} />
    </>
  )
  if (!supported) return table
  return (
    <Fallback fallback={table}>
      <div className="floors" role="group" aria-label="Floors">
        <button type="button" aria-pressed={shown === null} onClick={() => {
            props.onSelect(null)
            setFloor(null)
          }}
        >
          All floors
        </button>
        {building.floors.map((space) => (
          <button
            key={space.id}
            type="button"
            aria-pressed={shown === space.id}
            onClick={() => {
              if (focus && focus.floor.id !== space.id) props.onSelect(null)
              setFloor(space.id)
            }}
          >
            {space.name}
          </button>
        ))}
      </div>
      <div className="scene">
        <Suspense fallback={<p className="notice">Loading the building</p>}>
          <Building3D {...props} floor={shown} />
        </Suspense>
      </div>
    </Fallback>
  )
}

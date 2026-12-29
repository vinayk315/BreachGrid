import { useRef, useState, type PointerEvent } from 'react'
import type { Space } from '../../shared/api/client'
import type { Room } from '../building/model'
import { snap, type SpaceChange } from './editing'

interface Props {
  floor: Space
  rooms: Room[]
  chosen: string | null
  onChoose: (id: string) => void
  onChange: (change: SpaceChange & { id: string }) => void
}

interface Drag {
  room: Space
  resize: boolean
  startX: number
  startZ: number
  position: Space['position']
  size: Space['size']
}

/** The floor from above, in metres. Rooms are dragged to move and pulled at the corner to resize. */
export function FloorPlan({ floor, rooms, chosen, onChoose, onChange }: Props) {
  const plan = useRef<SVGSVGElement>(null)
  const [drag, setDrag] = useState<Drag | null>(null)

  function metres(event: PointerEvent): { x: number; z: number } {
    const matrix = plan.current?.getScreenCTM()
    if (!matrix) return { x: 0, z: 0 }
    const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse())
    return { x: point.x, z: point.y }
  }

  function begin(event: PointerEvent<SVGElement>, room: Space, resize: boolean) {
    event.stopPropagation()
    event.currentTarget.setPointerCapture(event.pointerId)
    const { x, z } = metres(event)
    onChoose(room.id)
    setDrag({ room, resize, startX: x, startZ: z, position: room.position, size: room.size })
  }

  function move(event: PointerEvent) {
    if (!drag) return
    const { x, z } = metres(event)
    const { position, size } = drag.room
    const dx = x - drag.startX
    const dz = z - drag.startZ
    if (drag.resize) {
      const width = snap(size.x + dx, 1, floor.size.x - position.x)
      const depth = snap(size.z + dz, 1, floor.size.z - position.z)
      setDrag({ ...drag, size: { ...size, x: width, z: depth } })
    } else {
      const left = snap(position.x + dx, 0, floor.size.x - size.x)
      const top = snap(position.z + dz, 0, floor.size.z - size.z)
      setDrag({ ...drag, position: { ...position, x: left, z: top } })
    }
  }

  function end() {
    if (!drag) return
    const { room, position, size } = drag
    if (position.x !== room.position.x || position.z !== room.position.z) onChange({ id: room.id, position })
    else if (size.x !== room.size.x || size.z !== room.size.z) onChange({ id: room.id, size })
    setDrag(null)
  }

  return (
    <svg
      ref={plan}
      className="plan"
      viewBox={`-0.2 -0.2 ${floor.size.x + 0.4} ${floor.size.z + 0.4}`}
      onPointerMove={move}
      onPointerUp={end}
      onPointerCancel={() => setDrag(null)}
      aria-hidden="true"
    >
      <rect width={floor.size.x} height={floor.size.z} className="ground" />
      {rooms.map(({ space, devices }) => {
        const { position, size } = drag?.room.id === space.id ? drag : space
        return (
          <g key={space.id} data-chosen={chosen === space.id} transform={`translate(${position.x} ${position.z})`}>
            <rect width={size.x} height={size.z} className="area" onPointerDown={(event) => begin(event, space, false)} />
            <text x={0.3} y={size.z - 0.35}>
              {space.name}
            </text>
            {devices.map(({ asset }) => (
              <circle key={asset.id} cx={asset.position.x} cy={asset.position.z} r={0.22} />
            ))}
            {chosen === space.id && (
              <rect
                x={size.x - 0.7}
                y={size.z - 0.7}
                width={0.7}
                height={0.7}
                className="corner"
                onPointerDown={(event) => begin(event, space, true)}
              />
            )}
          </g>
        )
      })}
    </svg>
  )
}

import { OrbitControls } from '@react-three/drei'
import { Canvas, useFrame, useThree, type ThreeEvent } from '@react-three/fiber'
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type ComponentRef, type RefObject } from 'react'
import {
  BoxGeometry,
  Color,
  EdgesGeometry,
  InstancedMesh,
  Matrix4,
  MeshBasicMaterial,
  MeshStandardMaterial,
  Vector3,
  type BufferGeometry,
} from 'three'
import type { Asset, Severity } from '../../shared/api/client'
import { SEVERITY_NAMES } from '../../shared/ui/names'
import { deviceShapes } from './devices'
import type { Building, Device, Room, Selection } from './model'

const COLOURS: Record<Severity, string> = {
  low: '#5c9dff',
  medium: '#f5c542',
  high: '#ff8a3d',
  critical: '#ff3b5c',
}
const CALM = { slab: '#1a2233', wall: '#3a4761', edge: '#5b6b8c', device: '#a9b8d4' }
const ACCENT = '#00d9ff'
/** Wide enough that an upper floor never hides a room below it from the starting view. */
const FLOOR_GAP = 12
const WALL_HEIGHT = 1.15

interface Props {
  building: Building
  /** The floor to show, or null for all of them. */
  floor: string | null
  selection: Selection
  focus: Room | undefined
  dimmed: boolean
  onSelect: (selection: Selection) => void
}

export default function Building3D({ building, floor, selection, focus, dimmed, onSelect }: Props) {
  const calmMotion = useReducedMotion()
  const labels: Labels = useRef(new Map<string, HTMLElement>())
  const visible = building.rooms.filter((room) => floor === null || room.floor.id === floor)
  // Draw continuously only while something moves. A calm building costs nothing.
  const waiting = visible.some((room) => needsSomeone(room))
  const levels = new Map(building.floors.map((space, index) => [space.id, floor === null ? index * FLOOR_GAP : 0]))
  const place = (room: Room) => new Vector3(room.space.position.x, levels.get(room.floor.id), room.space.position.z)

  const size = building.floors[0]?.size ?? { x: 16, y: 3, z: 10 }
  const middle = new Vector3(size.x / 2, floor === null ? ((levels.size - 1) * FLOOR_GAP) / 2 : 0, size.z / 2)
  const target = focus
    ? place(focus).add(new Vector3(focus.space.size.x / 2, 0.5, focus.space.size.z / 2))
    : middle
  const spread = Math.max(size.x, size.z)
  const distance = focus ? spread * 1.05 : spread * (floor === null ? 1.6 + 0.7 * (levels.size - 1) : 1.5)

  return (
    <>
    <Canvas
      frameloop={waiting && !calmMotion ? 'always' : 'demand'}
      dpr={[1, 2]}
      camera={{ fov: 35, near: 0.5, far: 300, position: [40, 34, 44] }}
      onPointerMissed={() => onSelect(null)}
      className={dimmed ? 'dimmed' : undefined}
      aria-hidden="true"
    >
      <color attach="background" args={['#0a0e14']} />
      <ambientLight intensity={1.1} />
      <directionalLight position={[12, 30, 18]} intensity={1.8} />
      <directionalLight position={[-20, 10, -10]} intensity={0.5} color="#7fb6ff" />
      <Camera target={target} distance={distance} jump={calmMotion} />
      {visible.map((room) => (
        <RoomMesh
          key={room.space.id}
          room={room}
          position={place(room)}
          selected={focus?.space.id === room.space.id}
          still={calmMotion}
          onSelect={onSelect}
        />
      ))}
      <Devices rooms={visible} place={place} selection={selection} onSelect={onSelect} />
      <LabelPlacer rooms={visible} place={place} labels={labels} />
    </Canvas>
      <div className="room-labels" aria-hidden="true">
        {visible.map((room) => (
          <span
            key={room.space.id}
            data-severity={room.severity ?? undefined}
            ref={(element) => {
              if (element) labels.current.set(room.space.id, element)
              return () => {
                labels.current.delete(room.space.id)
              }
            }}
          >
            {room.space.name}
            {room.severity && (
              <strong>
                {SEVERITY_NAMES[room.severity]}
                {room.alerts.length > 1 && `, ${room.alerts.length} alerts`}
              </strong>
            )}
          </span>
        ))}
      </div>
    </>
  )
}

type Labels = RefObject<Map<string, HTMLElement>>

/** Keeps each room's label, which is ordinary HTML, over the front edge of its room. */
function LabelPlacer(props: { rooms: Room[]; place: (room: Room) => Vector3; labels: Labels }) {
  const point = useMemo(() => new Vector3(), [])
  useFrame(({ camera, size }) => {
    for (const room of props.rooms) {
      const label = props.labels.current.get(room.space.id)
      if (!label) continue
      const { x: width, z: depth } = room.space.size
      point.copy(props.place(room)).add(new Vector3(width / 2, 0.1, depth - 0.5)).project(camera)
      const x = ((point.x + 1) / 2) * size.width
      const y = ((1 - point.y) / 2) * size.height
      label.style.transform = `translate(${x}px, ${y}px) translate(-50%, -50%)`
      label.style.visibility = point.z < 1 ? 'visible' : 'hidden'
    }
  })
  return null
}

/** True while a serious alert in the room has no owner. The room moves until someone takes it. */
function needsSomeone(room: Room): boolean {
  return room.alerts.some(
    (alert) => alert.status === 'open' && (alert.severity === 'critical' || alert.severity === 'high'),
  )
}

function RoomMesh(props: {
  room: Room
  position: Vector3
  selected: boolean
  still: boolean
  onSelect: (selection: Selection) => void
}) {
  const { room, position, selected, still, onSelect } = props
  const { x: width, z: depth } = room.space.size
  const [hovered, setHovered] = useState(false)
  const slab = useRef<MeshStandardMaterial>(null)
  const glow = useRef<MeshBasicMaterial>(null)
  const edges = useMemo(() => new EdgesGeometry(new BoxGeometry(width, WALL_HEIGHT, depth)), [width, depth])
  useEffect(() => () => edges.dispose(), [edges])

  const colour = room.severity && COLOURS[room.severity]
  const moving = needsSomeone(room) && !still
  const strength = room.severity === 'critical' ? 1 : room.severity === 'high' ? 0.75 : 0.45
  const lit = hovered || selected

  useFrame(({ clock }) => {
    if (!moving || !slab.current || !glow.current) return
    const wave = 0.5 + 0.5 * Math.sin(clock.elapsedTime * 3.4)
    slab.current.emissiveIntensity = strength * (0.16 + 0.4 * wave)
    glow.current.opacity = strength * (0.08 + 0.14 * wave)
  })

  function select(event: ThreeEvent<MouseEvent>) {
    event.stopPropagation()
    if (event.delta < 5) onSelect({ type: 'room', id: room.space.id })
  }

  return (
    <group position={position}>
      <mesh
        position={[width / 2, -0.08, depth / 2]}
        onClick={select}
        onPointerOver={(event) => {
          event.stopPropagation()
          setHovered(true)
        }}
        onPointerOut={() => setHovered(false)}
      >
        <boxGeometry args={[width - 0.08, 0.16, depth - 0.08]} />
        <meshStandardMaterial
          ref={slab}
          key={colour ?? 'calm'}
          color={lit && !colour ? '#263350' : CALM.slab}
          emissive={colour ?? '#000000'}
          emissiveIntensity={colour ? strength * 0.3 : 0}
          roughness={0.85}
        />
      </mesh>
      <lineSegments geometry={edges} position={[width / 2, WALL_HEIGHT / 2, depth / 2]}>
        <lineBasicMaterial color={selected ? ACCENT : (colour ?? CALM.edge)} transparent opacity={lit || colour ? 1 : 0.55} />
      </lineSegments>
      {(
        [
          [width / 2, 0.02, width, 0.06],
          [0.02, depth / 2, 0.06, depth],
        ] as const
      ).map(([x, z, w, d]) => (
        <mesh key={`${x}-${z}`} position={[x, WALL_HEIGHT / 2, z]} raycast={() => null}>
          <boxGeometry args={[w, WALL_HEIGHT, d]} />
          <meshStandardMaterial color={colour ?? CALM.wall} transparent opacity={colour ? 0.42 : 0.4} depthWrite={false} />
        </mesh>
      ))}
      {colour && (
        <mesh position={[width / 2, 1.3, depth / 2]} raycast={() => null}>
          <boxGeometry args={[width - 0.1, 2.6, depth - 0.1]} />
          <meshBasicMaterial ref={glow} color={colour} transparent opacity={strength * 0.12} depthWrite={false} />
        </mesh>
      )}
    </group>
  )
}

function Devices(props: {
  rooms: Room[]
  place: (room: Room) => Vector3
  selection: Selection
  onSelect: (selection: Selection) => void
}) {
  const shapes = useMemo(() => deviceShapes(), [])
  useEffect(() => () => Object.values(shapes).forEach((shape) => shape.dispose()), [shapes])
  const kinds = Object.keys(shapes) as Asset['kind'][]
  return kinds.map((kind) => {
    const devices = props.rooms.flatMap((room) =>
      room.devices
        .filter((device) => device.asset.kind === kind)
        .map((device) => {
          const { x, z } = device.asset.position
          return { device, position: props.place(room).add(new Vector3(x, 0, z)) }
        }),
    )
    if (devices.length === 0) return null
    // The number of copies is fixed when a mesh is made, so a new number makes a new mesh.
    return (
      <DeviceMesh
        key={`${kind}-${devices.length}`}
        shape={shapes[kind]}
        devices={devices}
        selection={props.selection}
        onSelect={props.onSelect}
      />
    )
  })
}

function DeviceMesh(props: {
  shape: BufferGeometry
  devices: { device: Device; position: Vector3 }[]
  selection: Selection
  onSelect: (selection: Selection) => void
}) {
  const { shape, devices, selection, onSelect } = props
  const mesh = useRef<InstancedMesh>(null)
  const invalidate = useThree((three) => three.invalidate)

  useLayoutEffect(() => {
    if (!mesh.current) return
    const matrix = new Matrix4()
    const colour = new Color()
    devices.forEach(({ device, position }, index) => {
      const worst = device.alerts[0]
      const chosen =
        (selection?.type === 'asset' && selection.id === device.asset.id) ||
        (selection?.type === 'alert' && device.alerts.some((alert) => alert.id === selection.id))
      const scale = chosen ? 1.2 : 1
      matrix.makeScale(scale, scale, scale).setPosition(position)
      mesh.current?.setMatrixAt(index, matrix)
      mesh.current?.setColorAt(index, colour.set(worst ? COLOURS[worst.severity] : chosen ? ACCENT : CALM.device))
    })
    mesh.current.instanceMatrix.needsUpdate = true
    if (mesh.current.instanceColor) mesh.current.instanceColor.needsUpdate = true
    mesh.current.computeBoundingSphere()
    invalidate()
  }, [devices, selection, invalidate])

  function select(event: ThreeEvent<MouseEvent>) {
    event.stopPropagation()
    const chosen = event.instanceId === undefined ? undefined : devices[event.instanceId]
    if (chosen && event.delta < 5) onSelect({ type: 'asset', id: chosen.device.asset.id })
  }

  return (
    <instancedMesh ref={mesh} args={[shape, undefined, devices.length]} onClick={select}>
      <meshStandardMaterial roughness={0.6} metalness={0.1} />
    </instancedMesh>
  )
}

const VIEW_FROM = new Vector3(0.62, 0.66, 0.85).normalize()

/** Moves to the target when it changes, and lets go as soon as the person moves the view. */
function Camera({ target, distance, jump }: { target: Vector3; distance: number; jump: boolean }) {
  const controls = useRef<ComponentRef<typeof OrbitControls>>(null)
  const travelling = useRef(true)
  const camera = useThree((three) => three.camera)
  const aspect = useThree((three) => three.size.width / three.size.height)
  const invalidate = useThree((three) => three.invalidate)
  // A narrow window needs more distance to fit the same width.
  const reach = distance * Math.max(1, 1.45 / aspect)
  const { x, y, z } = target

  useEffect(() => {
    travelling.current = true
    invalidate()
  }, [x, y, z, reach, invalidate])

  useFrame((_, delta) => {
    if (!controls.current || !travelling.current) return
    const goal = new Vector3(x, y, z)
    const place = goal.clone().addScaledVector(VIEW_FROM, reach)
    const step = jump ? 1 : 1 - Math.exp(-5 * Math.min(delta, 0.05))
    controls.current.target.lerp(goal, step)
    camera.position.lerp(place, step)
    controls.current.update()
    if (camera.position.distanceTo(place) < 0.02) travelling.current = false
    else invalidate()
  })

  return (
    <OrbitControls
      ref={controls}
      makeDefault
      enableDamping={!jump}
      minDistance={6}
      maxDistance={90}
      maxPolarAngle={1.35}
      onStart={() => {
        travelling.current = false
      }}
    />
  )
}

function useReducedMotion(): boolean {
  const [query] = useState(() => window.matchMedia('(prefers-reduced-motion: reduce)'))
  const [reduced, setReduced] = useState(query.matches)
  useEffect(() => {
    const change = () => setReduced(query.matches)
    query.addEventListener('change', change)
    return () => query.removeEventListener('change', change)
  }, [query])
  return reduced
}

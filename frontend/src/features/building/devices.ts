import { BoxGeometry, CylinderGeometry, type BufferGeometry } from 'three'
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'
import type { Asset } from '../../shared/api/client'

type Box = [width: number, height: number, depth: number, x: number, y: number, z: number]

function boxes(...parts: Box[]): BufferGeometry {
  const pieces = parts.map(([width, height, depth, x, y, z]) =>
    new BoxGeometry(width, height, depth).translate(x, y + height / 2, z),
  )
  return mergeGeometries(pieces)
}

/** One simple shape per kind of device, in metres. One shape is one draw call, however many devices there are. */
export function deviceShapes(): Record<Asset['kind'], BufferGeometry> {
  return {
    server: boxes(
      [0.8, 1.9, 0.9, 0, 0, 0],
      ...[0.25, 0.65, 1.05, 1.45].map((y): Box => [0.66, 0.26, 0.06, 0, y, 0.46]),
    ),
    workstation: boxes(
      [1.3, 0.06, 0.7, 0, 0.7, 0],
      [0.06, 0.7, 0.6, -0.58, 0, 0],
      [0.06, 0.7, 0.6, 0.58, 0, 0],
      [0.7, 0.42, 0.05, 0, 0.92, -0.15],
      [0.08, 0.18, 0.06, 0, 0.76, -0.17],
      [0.5, 0.03, 0.18, 0, 0.76, 0.16],
    ),
    network: boxes(
      [0.9, 1.1, 0.7, 0, 0, 0],
      [0.76, 0.1, 0.05, 0, 0.85, 0.36],
      [0.76, 0.1, 0.05, 0, 0.65, 0.36],
      [0.03, 0.5, 0.03, -0.35, 1.1, -0.2],
      [0.03, 0.5, 0.03, 0.35, 1.1, -0.2],
    ),
    printer: boxes([0.8, 0.7, 0.65, 0, 0, 0], [0.7, 0.2, 0.55, 0, 0.74, 0], [0.5, 0.03, 0.4, 0, 0.45, 0.45]),
    camera: mergeGeometries([
      new CylinderGeometry(0.05, 0.05, 1.6).translate(0, 0.8, 0),
      new CylinderGeometry(0.25, 0.25, 0.05).translate(0, 0.025, 0),
      new BoxGeometry(0.28, 0.24, 0.5).rotateX(0.35).translate(0, 1.7, 0.1),
    ]),
    iot: boxes([1.5, 0.85, 0.07, 0, 0.75, 0], [0.08, 0.75, 0.08, 0, 0, 0], [0.7, 0.04, 0.4, 0, 0, 0]),
  }
}

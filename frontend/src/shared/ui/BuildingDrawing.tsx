/** A two-floor plan in isometric projection, drawn from the same metres the 3D view uses. */

const SCALE = 24
type Room = readonly [x: number, z: number, width: number, depth: number]

const ROOMS: Room[] = [
  [0, 0, 6, 5],
  [6, 0, 10, 5],
  [0, 5, 7, 5],
  [7, 5, 9, 5],
]
const LEVELS = [0, 5.2]
const WALL = 1.3

function point(x: number, y: number, z: number): string {
  return `${((x - z) * 0.866 * SCALE).toFixed(1)},${(((x + z) * 0.5 - y) * SCALE).toFixed(1)}`
}

export function BuildingDrawing() {
  return (
    <svg viewBox="-225 -170 570 490" className="drawing" aria-hidden="true">
      {LEVELS.map((level) => (
        <g key={level}>
          {ROOMS.map(([x, z, width, depth]) => (
            <g key={`${x}-${z}`}>
              <polygon
                points={[
                  point(x, level, z),
                  point(x + width, level, z),
                  point(x + width, level, z + depth),
                  point(x, level, z + depth),
                ].join(' ')}
              />
              <polyline
                points={[
                  point(x, level, z + depth),
                  point(x, level + WALL, z + depth),
                  point(x, level + WALL, z),
                  point(x + width, level + WALL, z),
                  point(x + width, level, z),
                ].join(' ')}
              />
              <line
                x1={point(x, level, z).split(',')[0]}
                y1={point(x, level, z).split(',')[1]}
                x2={point(x, level + WALL, z).split(',')[0]}
                y2={point(x, level + WALL, z).split(',')[1]}
              />
            </g>
          ))}
        </g>
      ))}
    </svg>
  )
}

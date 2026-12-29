import { useState, type FormEvent } from 'react'
import { explain, type Session } from '../../shared/api/client'
import { useEditing } from './editing'

/** Creates an empty building with one floor, ready for the editor. */
export function StartBuilding({ session }: { session: Session }) {
  const { add } = useEditing(session)
  const [name, setName] = useState('')
  const [width, setWidth] = useState(20)
  const [depth, setDepth] = useState(12)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (add.isPending) return
    const size = { x: width, y: 3, z: depth }
    try {
      const building = await add.mutateAsync({ kind: 'building', name, size })
      await add.mutateAsync({ kind: 'floor', parent_id: building.id, name: 'Floor 1', size })
    } catch {
      // The message below comes from the mutation.
    }
  }

  return (
    <form className="start" onSubmit={(event) => void submit(event)}>
      <h3>Or draw your own building</h3>
      <label htmlFor="building-name">Name</label>
      <input id="building-name" required maxLength={80} value={name} onChange={(event) => setName(event.target.value)} />
      <div className="pair">
        <Metres label="Width in metres" value={width} onChange={setWidth} />
        <Metres label="Depth in metres" value={depth} onChange={setDepth} />
      </div>
      <button type="submit">Create building</button>
      <p role="alert" className="error">
        {add.error && explain(add.error)}
      </p>
    </form>
  )
}

export function Metres(props: { label: string; value: number; min?: number; onChange: (value: number) => void }) {
  const id = props.label.toLowerCase().replaceAll(' ', '-')
  return (
    <div>
      <label htmlFor={id}>{props.label}</label>
      <input
        id={id}
        type="number"
        min={props.min ?? 1}
        max={1000}
        step={0.5}
        required
        value={Number.isNaN(props.value) ? '' : props.value}
        onChange={(event) => props.onChange(event.target.valueAsNumber)}
      />
    </div>
  )
}

import { useState } from 'react'
import { explain, type Session } from '../../shared/api/client'
import { useEditing } from './editing'

const EXAMPLE = 'hostname,kind,ip,criticality,owner,floor,room\nsrv-01,server,192.0.2.10,4,IT,Floor 1,Server room'

/** Checks the file first and shows what would happen. Nothing is saved until the person confirms. */
export function ImportDevices({ session }: { session: Session }) {
  const { importDevices } = useEditing(session)
  const [csv, setCsv] = useState<string | null>(null)
  const { data: result, error } = importDevices

  async function read(file: File | undefined) {
    importDevices.reset()
    if (!file) return
    const text = await file.text()
    setCsv(text)
    importDevices.mutate({ csv: text, apply: false })
  }

  return (
    <div>
      <h3>Import devices</h3>
      <p className="muted">A CSV file, for example saved from Excel. Only hostname and kind are required.</p>
      <pre tabIndex={0} aria-label="Example file">
        {EXAMPLE}
      </pre>
      <label htmlFor="import-file">CSV file</label>
      <input
        id="import-file"
        type="file"
        accept=".csv,text/csv"
        onChange={(event) => void read(event.target.files?.[0])}
      />
      <div role="status">
        {result && result.problems.length === 0 && (
          <p>
            {result.applied ? 'Imported: ' : 'Ready to import: '}
            {result.added} new, {result.updated} updated.
          </p>
        )}
        {result && result.problems.length > 0 && (
          <>
            <p className="error">Nothing was imported. Fix these lines and choose the file again.</p>
            <ul className="plain">
              {result.problems.map((item) => (
                <li key={`${item.line}-${item.problem}`}>
                  Line {item.line}: {item.problem}
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
      {result && !result.applied && result.problems.length === 0 && csv !== null && (
        <button type="button" className="primary" onClick={() => importDevices.mutate({ csv, apply: true })}>
          Import devices
        </button>
      )}
      <p role="alert" className="error">
        {error && explain(error)}
      </p>
    </div>
  )
}

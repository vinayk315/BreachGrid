import type { Severity } from '../api/client'
import { SEVERITY_NAMES } from './names'

const SHAPES: Record<Severity, string> = {
  low: 'M8 3a5 5 0 1 0 0 10a5 5 0 0 0 0-10Z',
  medium: 'M8 1.5 14.5 8 8 14.5 1.5 8Z',
  high: 'M8 1.5 15 14H1Z',
  critical: 'M5.2 1h5.6L15 5.2v5.6L10.8 15H5.2L1 10.8V5.2Z',
}

/** Severity as a shape and a word, so it never depends on colour alone. */
export function SeverityLabel({ severity, count }: { severity: Severity; count?: number }) {
  return (
    <span className="severity" data-severity={severity}>
      <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
        <path d={SHAPES[severity]} fill="currentColor" />
      </svg>
      {SEVERITY_NAMES[severity]}
      {count !== undefined && count > 1 && <span className="count">seen {count} times</span>}
    </span>
  )
}

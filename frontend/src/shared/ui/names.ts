import type { Asset, Severity, Status } from '../api/client'

export const SEVERITY_NAMES: Record<Severity, string> = {
  low: 'Low',
  medium: 'Medium',
  high: 'High',
  critical: 'Critical',
}

export const STATUS_NAMES: Record<Status, string> = {
  open: 'Open',
  acknowledged: 'Acknowledged',
  in_progress: 'In progress',
  resolved: 'Resolved',
  false_positive: 'False positive',
}

export const KIND_NAMES: Record<Asset['kind'], string> = {
  workstation: 'Workstation',
  server: 'Server',
  network: 'Network device',
  printer: 'Printer',
  camera: 'Camera',
  iot: 'Smart device',
}

export const CRITICALITY_NAMES = ['', 'Minor', 'Normal', 'Important', 'Essential'] as const

export function showTime(value: string): string {
  const time = new Date(value)
  const today = new Date().toDateString() === time.toDateString()
  return today ? time.toLocaleTimeString() : time.toLocaleString()
}

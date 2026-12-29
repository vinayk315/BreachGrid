import type { Alert, Asset, Incident, State } from '../../shared/api/client'

export const stateKey = ['state'] as const

export function isActive(alert: Pick<Alert, 'status'>): boolean {
  return alert.status === 'open' || alert.status === 'acknowledged' || alert.status === 'in_progress'
}

/** Adds one live alert. Closed alerts leave the state, because it holds active alerts only. */
export function applyAlert(state: State, alert: Alert, cursor: string): State {
  const known = state.alerts.find((other) => other.id === alert.id)
  if (known && known.version > alert.version) return { ...state, cursor }
  const others = state.alerts.filter((other) => other.id !== alert.id)
  return { ...state, cursor, alerts: isActive(alert) ? [...others, alert] : others }
}

export function applyAsset(state: State, asset: Asset, cursor: string): State {
  const known = state.assets.find((other) => other.id === asset.id)
  if (known && known.version > asset.version) return { ...state, cursor }
  return { ...state, cursor, assets: [...state.assets.filter((other) => other.id !== asset.id), asset] }
}

export function applyIncident(state: State, incident: Incident, cursor: string): State {
  const known = state.incidents.find((other) => other.id === incident.id)
  if (known && known.version > incident.version) return { ...state, cursor }
  const others = state.incidents.filter((other) => other.id !== incident.id)
  return { ...state, cursor, incidents: incident.status === 'open' ? [incident, ...others] : others }
}

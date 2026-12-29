import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { API, api, unwrap, type Alert, type Asset, type Incident, type State } from '../../shared/api/client'
import { sessionKey } from '../session/session'
import { applyAlert, applyAsset, applyIncident, stateKey } from './state'

/** The server sends something every 5 seconds. Silence for this long means the data may be out of date. */
const SILENCE = 9_000

/** The building and its active alerts, kept current by the live stream. */
export function useLiveState() {
  const queries = useQueryClient()
  const query = useQuery({
    queryKey: stateKey,
    queryFn: async () => unwrap(await api.GET('/state')),
    staleTime: Infinity,
    refetchOnReconnect: false,
    refetchOnWindowFocus: false,
  })
  const [stale, setStale] = useState(false)
  const loaded = query.data !== undefined

  useEffect(() => {
    if (!loaded) return
    let source: EventSource | undefined
    let retry: ReturnType<typeof setTimeout> | undefined
    let failures = 0
    let lastHeard = Date.now()
    let stopped = false

    function heard() {
      lastHeard = Date.now()
      failures = 0
      setStale(false)
    }

    function update<T>(event: MessageEvent<string>, apply: (state: State, item: T, cursor: string) => State) {
      heard()
      const item = JSON.parse(event.data) as T
      queries.setQueryData<State>(stateKey, (state) => state && apply(state, item, event.lastEventId))
    }

    function connectLater() {
      source?.close()
      retry = setTimeout(connect, Math.min(1000 * 2 ** failures++, 8000))
    }

    async function reload() {
      source?.close()
      try {
        await queries.refetchQueries({ queryKey: stateKey }, { throwOnError: true })
        if (!stopped) connect()
      } catch {
        if (!stopped) retry = setTimeout(() => void reload(), 2000)
      }
    }

    function connect() {
      const cursor = queries.getQueryData<State>(stateKey)?.cursor ?? ''
      source = new EventSource(`${API}/stream?after=${encodeURIComponent(cursor)}`)
      source.addEventListener('heartbeat', heard)
      source.addEventListener('alert.changed', (event) => {
        update<Alert>(event, applyAlert)
        const { id } = JSON.parse(event.data) as Alert
        void queries.invalidateQueries({ queryKey: ['alert', id] })
        void queries.invalidateQueries({ queryKey: ['closed'] })
        void queries.invalidateQueries({ queryKey: ['incident'] })
      })
      source.addEventListener('incident.changed', (event) => {
        update<Incident>(event, applyIncident)
        void queries.invalidateQueries({ queryKey: ['incident'] })
      })
      source.addEventListener('asset.changed', (event) => update<Asset>(event, applyAsset))
      source.addEventListener('reset', () => void reload())
      source.onerror = () => {
        // The stream also ends when the session does, so ask which it was.
        void queries.invalidateQueries({ queryKey: sessionKey })
        connectLater()
      }
    }

    connect()
    const watch = setInterval(() => setStale(Date.now() - lastHeard > SILENCE), 1000)
    return () => {
      stopped = true
      source?.close()
      clearTimeout(retry)
      clearInterval(watch)
    }
  }, [loaded, queries])

  return { ...query, stale }
}

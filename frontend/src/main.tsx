import '@fontsource-variable/ibm-plex-sans/index.css'
import { QueryCache, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './App'
import { forgetSession } from './features/session/session'
import { ApiError } from './shared/api/client'
import './styles.css'

const queries: QueryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 2 },
  },
  queryCache: new QueryCache({
    // The session ended on the server, so return to the sign-in screen.
    onError: (error) => {
      if (error instanceof ApiError && error.status === 401) forgetSession(queries)
    },
  }),
})

const root = document.getElementById('root')
if (!root) throw new Error('index.html has no #root element')
createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={queries}>
      <App />
    </QueryClientProvider>
  </StrictMode>,
)

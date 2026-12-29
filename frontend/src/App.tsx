import { useSession } from './features/session/session'
import { SignIn } from './features/session/SignIn'
import { Workspace } from './features/workspace/Workspace'

export function App() {
  const { data: session, error, isPending, refetch } = useSession()
  if (session) return <Workspace session={session} />
  if (isPending) return <main className="message" aria-busy="true" />
  if (error)
    return (
      <main className="message">
        <h1>BreachGrid cannot be reached</h1>
        <p role="alert">Check that the service is running, then try again.</p>
        <button type="button" className="primary" onClick={() => void refetch()}>
          Try again
        </button>
      </main>
    )
  return <SignIn />
}

import { Activity } from './features/activity/Activity'
import { useSession, useSignOut } from './features/session/session'
import { SignIn } from './features/session/SignIn'
import type { Session } from './shared/api/client'

const ROLES = { viewer: 'Viewer', analyst: 'Analyst', admin: 'Administrator' } as const

export function App() {
  const { data: session, error, isPending, refetch } = useSession()
  if (isPending) return <main className="message" aria-busy="true" />
  if (error)
    return (
      <main className="message">
        <h1>SENTINEL-X cannot be reached</h1>
        <p role="alert">Check that the service is running, then try again.</p>
        <button type="button" className="primary" onClick={() => void refetch()}>
          Try again
        </button>
      </main>
    )
  return session ? <Workspace session={session} /> : <SignIn />
}

function Workspace({ session }: { session: Session }) {
  const signOut = useSignOut(session)
  return (
    <>
      <header>
        <span className="name">SENTINEL-X</span>
        <span className="person">
          {session.user.name}, {ROLES[session.user.role]}
        </span>
        <button type="button" onClick={() => signOut.mutate()}>
          Sign out
        </button>
      </header>
      <main className="workspace">
        {signOut.error && (
          <p role="alert" className="error">
            You are still signed in: the server did not answer. Try again.
          </p>
        )}
        <h1>No building yet</h1>
        <p className="muted">
          The foundation is running. The building and its live alerts arrive with the next milestone.
        </p>
        {session.user.role === 'admin' && <Activity session={session} />}
      </main>
    </>
  )
}

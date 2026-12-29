import { useState, type FormEvent } from 'react'
import { ApiError } from '../../shared/api/client'
import { BuildingDrawing } from '../../shared/ui/BuildingDrawing'
import { COMPANY_SIGN_IN, useSignIn, useSignInMethods } from './session'

function explain(error: Error): string {
  if (!(error instanceof ApiError)) return 'The server cannot be reached. Check that SENTINEL-X is running.'
  if (error.status === 401 || error.status === 422) return 'The email or password is not correct.'
  if (error.status === 429) {
    const minutes = Math.ceil((error.retryAfter ?? 60) / 60)
    return `Too many attempts. Try again in ${minutes} ${minutes === 1 ? 'minute' : 'minutes'}.`
  }
  return 'The server had a problem. Try again shortly.'
}

/** Why the company's sign-in page sent the person back here, if it did. */
function companyProblem(): string | null {
  const reason = new URLSearchParams(window.location.search).get('company-sign-in')
  if (!reason) return null
  window.history.replaceState(null, '', '/')
  return reason === 'no-account'
    ? 'Your company account works, but you have no access here yet. Ask an administrator to add you.'
    : 'Signing in with your company account did not work. Try again.'
}

export function SignIn() {
  const signIn = useSignIn()
  const { data: methods } = useSignInMethods()
  const [returned] = useState(companyProblem)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')

  function submit(event: FormEvent) {
    event.preventDefault()
    if (!signIn.isPending) signIn.mutate({ email, password }, { onError: () => setPassword('') })
  }

  return (
    <main className="sign-in">
      <div className="sign-in-drawing">
        <BuildingDrawing />
      </div>
      <form onSubmit={submit}>
        <h1>SENTINEL-X</h1>
        <p>Sign in to see the building.</p>
        {methods?.company && (
          <a className="button" href={COMPANY_SIGN_IN}>
            Sign in with {methods.company}
          </a>
        )}
        {methods?.password !== false && (
          <>
            <label htmlFor="email">Email</label>
            <input
              id="email"
              type="email"
              autoComplete="username"
              required
              maxLength={254}
              autoFocus
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
            <label htmlFor="password">Password</label>
            <input
              id="password"
              type="password"
              autoComplete="current-password"
              required
              maxLength={256}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
            <button type="submit" className="primary" aria-disabled={signIn.isPending}>
              {signIn.isPending ? 'Signing in' : 'Sign in'}
            </button>
          </>
        )}
        <p role="alert" className="error">
          {signIn.error ? explain(signIn.error) : returned}
        </p>
      </form>
    </main>
  )
}

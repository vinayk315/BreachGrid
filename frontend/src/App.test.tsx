import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test, vi } from 'vitest'
import { App } from './App'

const SESSION = {
  user: { id: '019b0000-0000-7000-8000-000000000001', name: 'Asha', role: 'viewer' },
  csrf_token: 'token-from-server',
  expires_at: '2030-01-01T00:00:00Z',
}

class SilentStream {
  addEventListener() {}
  close() {}
}

let server: Record<string, () => Response>
const requests: Request[] = []

beforeEach(() => {
  requests.length = 0
  server = {
    'GET /session': () => new Response(null, { status: 401 }),
    'GET /session/methods': () => Response.json({ password: true, company: null }),
    'GET /state': () => Response.json({ cursor: 'a-0', spaces: [], assets: [], alerts: [], incidents: [], people: [] }),
  }
  vi.stubGlobal('EventSource', SilentStream)
  vi.stubGlobal('fetch', async (request: Request) => {
    requests.push(request)
    const path = new URL(request.url).pathname.replace('/api/v1', '')
    const answer = server[`${request.method} ${path}`]
    if (!answer) throw new TypeError('Failed to fetch')
    return answer()
  })
})

function open() {
  const queries = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={queries}>
      <App />
    </QueryClientProvider>,
  )
}

async function submit() {
  await userEvent.type(await screen.findByLabelText('Email'), 'asha@example.com')
  await userEvent.type(screen.getByLabelText('Password'), 'secret{Enter}')
}

test('signs in, then signs out with the CSRF token', async () => {
  server['POST /session'] = () => Response.json(SESSION)
  server['DELETE /session'] = () => new Response(null, { status: 204 })
  open()
  await submit()
  expect(await screen.findByText('Asha, Viewer')).toBeVisible()
  expect(await screen.findByText('Ask an administrator to set one up.')).toBeVisible()

  await userEvent.click(screen.getByRole('button', { name: 'Sign out' }))
  expect(await screen.findByLabelText('Email')).toBeVisible()
  expect(requests.find((request) => request.method === 'DELETE')?.headers.get('X-CSRF-Token')).toBe('token-from-server')
})

test.each([
  [() => new Response(null, { status: 401 }), 'The email or password is not correct.'],
  [() => new Response(null, { status: 429, headers: { 'Retry-After': '61' } }), 'Try again in 2 minutes.'],
  [() => new Response(null, { status: 503 }), 'The server had a problem.'],
  [undefined, 'The server cannot be reached.'],
])('explains a failed sign-in %#', async (answer, message) => {
  if (answer) server['POST /session'] = answer
  open()
  await submit()
  expect(await screen.findByText(message, { exact: false })).toBeVisible()
  expect(screen.getByLabelText('Password')).toHaveValue('')
  expect(screen.getByLabelText('Email')).toHaveValue('asha@example.com')
})

test('says so when signing out fails, instead of pretending', async () => {
  server['GET /session'] = () => Response.json(SESSION)
  open()
  await userEvent.click(await screen.findByRole('button', { name: 'Sign out' }))
  expect(await screen.findByText(/The server cannot be reached/)).toBeVisible()
})

test('offers to try again when the server is down', async () => {
  delete server['GET /session']
  open()
  const retry = await screen.findByRole('button', { name: 'Try again' })
  server['GET /session'] = () => Response.json(SESSION)
  await userEvent.click(retry)
  expect(await screen.findByText('Asha, Viewer')).toBeVisible()
})

test('offers the company account, and only that when passwords are off', async () => {
  server['GET /session/methods'] = () => Response.json({ password: false, company: 'Example Ltd' })
  open()
  const link = await screen.findByRole('link', { name: 'Sign in with Example Ltd' })
  expect(link).toHaveAttribute('href', expect.stringMatching(/\/api\/v1\/session\/company$/))
  expect(screen.queryByLabelText('Password')).not.toBeInTheDocument()
})

test('explains why the company account gave no access', async () => {
  window.history.replaceState(null, '', '/?company-sign-in=no-account')
  open()
  expect(await screen.findByText(/Ask an administrator to add you/)).toBeVisible()
  expect(window.location.search).toBe('')
})

import { execFileSync, spawn } from 'node:child_process'

const backend = { cwd: '../backend' }

/** Creates a database with one administrator and starts the real service on it. */
export default async function setup() {
  process.env.SENTINEL_NEW_PASSWORD = process.env.E2E_PASSWORD = 'browser tests at noon'
  execFileSync(
    'uv',
    ['run', 'sentinel', 'setup', '--email', 'admin@example.com', '--name', 'Demo Admin'],
    backend,
  )

  const service = spawn('uv', ['run', '--no-sync', 'python', '-m', 'sentinel', 'serve'], {
    ...backend,
    stdio: 'ignore',
    detached: true,
  })
  const url = `http://localhost:${process.env.SENTINEL_PORT}/health/ready`
  for (let attempt = 0; ; attempt++) {
    const ready = await fetch(url).then((r) => r.ok, () => false)
    if (ready) break
    if (attempt === 100) throw new Error('the service did not start')
    await new Promise((resolve) => setTimeout(resolve, 200))
  }
  return () => {
    if (service.pid) process.kill(-service.pid)
  }
}

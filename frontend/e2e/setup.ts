import { execFileSync, spawn } from 'node:child_process'
import { createServer } from 'node:http'
import type { AddressInfo } from 'node:net'

const backend = { cwd: '../backend' }

/** Stands in for a language model. The second statement breaks a rule, so the service must remove it. */
async function startModel() {
  const answer = {
    findings: [
      { text: 'Someone signed in after many wrong passwords.', facts: ['F1', 'F5'] },
      { text: 'This is a false positive.', facts: ['F1'] },
    ],
    checks: [{ text: 'Check where the account was used next.', facts: ['F3'] }],
  }
  const server = createServer((_, response) => {
    response.end(JSON.stringify({ message: { content: JSON.stringify(answer) } }))
  })
  await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve))
  process.env.BREACHGRID_AI_PROVIDER = 'ollama'
  process.env.BREACHGRID_AI_URL = `http://127.0.0.1:${(server.address() as AddressInfo).port}`
  return server
}

/** Creates a database with one administrator and starts the real service on it. */
export default async function setup() {
  process.env.BREACHGRID_NEW_PASSWORD = process.env.E2E_PASSWORD = 'browser tests at noon'
  execFileSync(
    'uv',
    ['run', 'breachgrid', 'setup', '--email', 'admin@example.com', '--name', 'Demo Admin'],
    backend,
  )

  const sources = execFileSync('uv', ['run', '--no-sync', 'breachgrid', 'add-source', '--name', 'Browser tests'], {
    ...backend,
    encoding: 'utf8',
  })
  process.env.E2E_SOURCE_KEY = /bg_\S+/.exec(sources)?.[0]

  const model = await startModel()
  const service = spawn('uv', ['run', '--no-sync', 'python', '-m', 'breachgrid', 'serve'], {
    ...backend,
    stdio: 'ignore',
    detached: true,
  })
  const url = `http://localhost:${process.env.BREACHGRID_PORT}/health/ready`
  for (let attempt = 0; ; attempt++) {
    const ready = await fetch(url).then((r) => r.ok, () => false)
    if (ready) break
    if (attempt === 100) throw new Error('the service did not start')
    await new Promise((resolve) => setTimeout(resolve, 200))
  }
  process.env.E2E_SERVICE = String(service.pid)
  return () => {
    model.close()
    if (service.pid) process.kill(-service.pid)
  }
}

import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { defineConfig } from '@playwright/test'

// Each run gets a new database. The config is loaded once per worker, so the path is shared by environment.
process.env.BREACHGRID_DATA_DIR ??= mkdtempSync(join(tmpdir(), 'breachgrid-e2e-'))
process.env.BREACHGRID_PORT ??= '8499'

export default defineConfig({
  testDir: 'e2e',
  forbidOnly: !!process.env.CI,
  workers: 1,
  reporter: 'list',
  globalSetup: './e2e/setup.ts',
  use: {
    baseURL: `http://localhost:${process.env.BREACHGRID_PORT}`,
    screenshot: 'only-on-failure',
    launchOptions: {
      executablePath: process.env.CHROMIUM_PATH,
      args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
    },
  },
})

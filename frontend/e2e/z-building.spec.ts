import { expect, test, type Page } from '@playwright/test'
import { expectAccessible, signIn } from './helpers.ts'

// These tests share one database and build on each other, so they run in order after the session tests.
test.describe.configure({ mode: 'serial' })

let delivery = 0

async function sendAlert(page: Page, fields: Record<string, unknown> = {}) {
  const response = await page.request.post('/api/v1/ingest/alerts', {
    headers: { Authorization: `Bearer ${process.env.E2E_SOURCE_KEY}` },
    data: {
      external_id: `e2e-${++delivery}`,
      host: 'ws-eng-01',
      rule: 'e2e',
      title: 'Test alert',
      severity: 'critical',
      occurred_at: new Date().toISOString(),
      ...fields,
    },
  })
  expect(response.status()).toBe(202)
}

function alertButton(page: Page, title: string) {
  return page.getByRole('region', { name: 'Alerts' }).getByRole('button', { name: title })
}

test('R13: one click loads the office and plays the intrusion', async ({ page }) => {
  test.setTimeout(90_000)
  await signIn(page)
  await page.getByRole('button', { name: 'Load the sample office' }).click()
  await expect(page.getByRole('heading', { name: 'Sample office' })).toBeVisible()
  await expect(page.locator('canvas')).toBeVisible()
  await expect(alertButton(page, 'Large upload to an outside address')).toBeVisible({ timeout: 60_000 })
  await expect(page.getByText('2 rooms need attention')).toBeVisible()
  await expect(page.locator('.room-labels span')).toHaveCount(8)
  await expect(page.locator('.room-labels').getByText('Server room')).toBeInViewport()
  await expect(alertButton(page, 'Repeated failed logins')).toContainText('seen 14 times')
  await expect(alertButton(page, 'Unknown device joined the network')).toContainText('Unplaced')
  await expectAccessible(page)
})

test('R6: a second screen changes without a refresh', async ({ page, browser }) => {
  await signIn(page)
  const second = await (await browser.newContext()).newPage()
  await signIn(second)
  await expect(second.getByRole('heading', { name: 'Alerts' })).toBeVisible()
  await second.getByRole('button', { name: 'Table' }).click()
  const room = second.getByRole('row', { name: /^Engineering/ })
  await expect(room).toContainText('None')
  await sendAlert(page)
  await expect(room).toContainText('Critical', { timeout: 1000 })
  await second.context().close()
})

test('R11: an alert is handled from start to finish with the keyboard only', async ({ page }) => {
  await signIn(page)
  const press = async (name: string) => {
    const button = page.getByRole('button', { name, exact: true })
    for (let step = 0; step < 80; step++) {
      if (await button.evaluate((element) => element === document.activeElement, undefined, { timeout: 5000 })) {
        await page.keyboard.press('Enter')
        return
      }
      await page.keyboard.press('Tab')
    }
    throw new Error(`the keyboard cannot reach ${name}`)
  }
  const row = alertButton(page, 'Test alert')
  await row.focus()
  await page.keyboard.press('Enter')
  const details = page.getByRole('complementary', { name: 'Details' })
  await expect(details.getByRole('heading', { name: 'Test alert' })).toBeVisible()
  await expect(page.locator('.room-labels span')).toHaveCount(4)
  await expect(page.locator('.room-labels').getByText('Engineering')).toBeInViewport()
  await expectAccessible(page)

  await press('Take this alert')
  await expect(details.getByLabel('Owner')).toHaveValue(/.+/)
  await expect(details.getByText('Acknowledged', { exact: true })).toBeVisible()
  await press('Resolve')
  await expect(details.getByLabel('What was done to fix it?')).toBeFocused()
  await page.keyboard.type('Reimaged the workstation')
  await press('Resolve')
  await expect(row).toHaveCount(0)
  await expect(details.getByText('Reimaged the workstation')).toBeVisible()
  await expect(details.getByRole('button', { name: 'Reopen' })).toBeVisible()
})

test('alert text from an attacker is shown as text', async ({ page }) => {
  await signIn(page)
  await expect(page.getByRole('heading', { name: 'Alerts' })).toBeVisible()
  let attacked = false
  await page.exposeFunction('attacked', () => {
    attacked = true
  })
  const hostile = '<img src=x onerror=attacked()><script>attacked()</script>'
  await sendAlert(page, { title: hostile, rule: 'hostile', evidence: { user: hostile, [hostile]: { deep: hostile } } })
  await alertButton(page, hostile).click()
  const details = page.getByRole('complementary', { name: 'Details' })
  await expect(details.getByRole('heading', { name: hostile })).toBeVisible()
  await expect(details.getByText(hostile).last()).toBeVisible()
  expect(await page.locator('img').count()).toBe(0)
  expect(attacked).toBe(false)
})

test('an administrator moves a device, and its room follows', async ({ page }) => {
  await signIn(page)
  await page.getByRole('button', { name: 'Table' }).click()
  await page.getByRole('button', { name: 'ws-eng-01', exact: true }).click()
  await page.getByLabel('Room', { exact: true }).selectOption({ label: 'Boardroom' })
  await page.getByRole('button', { name: 'Save changes' }).click()
  await expect(page.getByRole('row', { name: /^Boardroom/ })).toContainText('ws-eng-01')
  await expect(page.getByRole('row', { name: /^Boardroom/ })).toContainText('Critical')
  await expectAccessible(page)
})

test('the AI analyst shows its evidence and nothing that failed a check', async ({ page }) => {
  await signIn(page)
  await alertButton(page, 'Login succeeded after password guessing').click()
  const panel = page.getByRole('region', { name: 'AI analyst' })
  await expect(panel.getByText('runs on this computer')).toBeVisible()
  await panel.getByRole('button', { name: 'Explain this alert' }).click()
  await expect(panel.getByText('Someone signed in after many wrong passwords.')).toBeVisible()
  await expect(panel.getByText('Based on: alert title, times seen')).toBeVisible()
  await expect(panel.getByText('1 statement was removed')).toBeVisible()
  await expect(panel.getByText('false positive')).toHaveCount(0)
  await panel.getByText('What the model was given').click()
  await expect(panel.getByText('srv-files-01').first()).toBeVisible()
  await expectAccessible(page)
})

test('related alerts are handled as one incident', async ({ page }) => {
  await signIn(page)
  const details = page.getByRole('complementary', { name: 'Details' })
  await alertButton(page, 'Login succeeded after password guessing').click()
  await details.getByRole('button', { name: 'Add', exact: true }).click()
  await expect(details.getByText('Open incident')).toBeVisible()
  await details.getByLabel('Title').fill('Break-in through finance')
  await details.getByRole('button', { name: 'Rename' }).click()
  await expect(details.getByRole('heading', { name: 'Break-in through finance' })).toBeVisible()

  await alertButton(page, 'Large upload to an outside address').click()
  await details.getByLabel('Handle together').selectOption({ label: 'Break-in through finance' })
  await details.getByRole('button', { name: 'Add', exact: true }).click()
  await details.getByRole('button', { name: 'Break-in through finance' }).click()
  await expect(details.getByText('2 alerts are still active. Close them first.')).toBeVisible()
  await expect(details.getByText('You added an alert')).toBeVisible()
  await expectAccessible(page)

  await page.getByRole('button', { name: 'Incidents 1' }).click()
  await expect(alertButton(page, 'Break-in through finance')).toContainText('2 alerts')
})

test('everything works without 3D', async ({ page }) => {
  await page.addInitScript(() => {
    HTMLCanvasElement.prototype.getContext = () => null
  })
  await signIn(page)
  await expect(page.getByText('This browser cannot show the 3D view.')).toBeVisible()
  await expect(page.getByRole('row', { name: /^Server room/ })).toContainText('Critical')
})

test('the page fits a phone', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 })
  await signIn(page)
  await expect(page.getByRole('heading', { name: 'Alerts' })).toBeAttached()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360)
})

test('R12: a frozen server is reported within 10 seconds, and recovery is automatic', async ({ page }) => {
  await signIn(page)
  await expect(page.getByRole('heading', { name: 'Alerts' })).toBeVisible()
  await page.waitForTimeout(1000)
  const service = Number(process.env.E2E_SERVICE)
  process.kill(-service, 'SIGSTOP')
  try {
    await expect(page.getByText('Connection lost.')).toBeVisible({ timeout: 10_000 })
  } finally {
    process.kill(-service, 'SIGCONT')
  }
  await expect(page.getByText('Connection lost.')).toBeHidden({ timeout: 10_000 })
})

test('an administrator replaces the sample office with a real building', async ({ page }) => {
  await signIn(page)
  await page.getByRole('button', { name: 'Edit', exact: true }).click()
  await expectAccessible(page)
  await page.getByLabel('Type Sample office to confirm').fill('Sample office')
  await page.getByRole('button', { name: 'Remove building' }).click()
  await page.locator('#building-name').fill('Head office')
  await page.getByRole('button', { name: 'Create building' }).click()
  await expect(page.getByRole('heading', { name: 'Head office' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Run simulation' })).toHaveCount(0)

  await page.getByRole('button', { name: 'Edit', exact: true }).click()
  await page.getByRole('button', { name: 'Add room' }).click()
  await expect(page.getByRole('heading', { name: 'Selected room' })).toBeVisible()
  await page.getByLabel('Name', { exact: true }).fill('Server room')
  await page.getByRole('button', { name: 'Save', exact: true }).click()
  await page.getByRole('button', { name: 'Add room' }).click()
  const second = page.locator('.plan g').nth(1).locator('.area')
  await expect(second).toBeVisible()

  // Drag the second room 5 metres to the right.
  const box = await second.boundingBox()
  if (!box) throw new Error('the room is not on the screen')
  const metre = box.width / 4
  await page.mouse.move(box.x + metre, box.y + metre * 2)
  await page.mouse.down()
  await page.mouse.move(box.x + metre * 6, box.y + metre * 2, { steps: 5 })
  await page.mouse.up()
  await expect(page.getByLabel('From the left')).toHaveValue('9')

  // A room cannot be put on top of another one.
  await page.getByLabel('From the left').fill('1')
  await page.getByRole('button', { name: 'Save', exact: true }).click()
  await expect(page.getByText('Room 1 overlaps Server room.')).toBeVisible()

  const file = (text: string) => ({ name: 'devices.csv', mimeType: 'text/csv', buffer: Buffer.from(text) })
  await page.getByLabel('CSV file').setInputFiles(file('hostname,kind,room\nsrv-1,server,Cellar\n'))
  await expect(page.getByText("Line 2: room 'Cellar' does not exist")).toBeVisible()
  await page.getByLabel('CSV file').setInputFiles(file('hostname,kind,room\nsrv-1,server,Server room\npc-1,workstation,Room 1\n'))
  await expect(page.getByText('Ready to import: 2 new, 0 updated.')).toBeVisible()
  await page.getByRole('button', { name: 'Import devices' }).click()
  await expect(page.getByText('Imported: 2 new, 0 updated.')).toBeVisible()
  await expectAccessible(page)

  await sendAlert(page, { host: 'srv-1', title: 'Alert in the real building' })
  await page.getByRole('button', { name: 'Table' }).click()
  await expect(page.getByRole('row', { name: /^Server room/ })).toContainText('Critical')
})

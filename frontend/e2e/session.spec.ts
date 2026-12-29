import { expect, test } from '@playwright/test'
import { expectAccessible, signIn } from './helpers.ts'

test('sign in, stay signed in, sign out', async ({ page, context }) => {
  const problems: string[] = []
  page.on('console', (message) => {
    // The browser logs every 401. The first session check is one by design.
    if (message.type() === 'error' && !message.text().includes('401')) problems.push(message.text())
  })
  page.on('pageerror', (error) => problems.push(error.message))

  await signIn(page)
  await expect(page.getByText('Demo Admin, Administrator')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Load the sample office' })).toBeVisible()
  await expectAccessible(page)

  const [cookie] = await context.cookies()
  if (!cookie) throw new Error('no session cookie')
  expect(cookie).toMatchObject({ name: '__Host-session', httpOnly: true, secure: true, sameSite: 'Strict' })
  expect(await page.evaluate(() => document.cookie + JSON.stringify(localStorage))).toBe('{}')

  await page.reload()
  await expect(page.getByText('Demo Admin, Administrator')).toBeVisible()

  await page.getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByLabel('Email')).toBeVisible()
  await context.addCookies([cookie])
  await page.reload()
  await expect(page.getByLabel('Email'), 'a copied cookie is useless after signing out').toBeVisible()
  expect(problems, 'no script, style or security policy errors').toEqual([])
})

test('a wrong password is explained and the page is accessible', async ({ page }) => {
  await signIn(page, 'wrong')
  await expect(page.getByText('The email or password is not correct.')).toBeVisible()
  await expectAccessible(page)
})

test('the sign-in form fits a small phone', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 568 })
  await page.goto('/')
  await page.getByRole('button', { name: 'Sign in' }).scrollIntoViewIfNeeded()
  await expect(page.getByRole('button', { name: 'Sign in' })).toBeInViewport()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320)
})

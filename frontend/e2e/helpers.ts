import AxeBuilder from '@axe-core/playwright'
import { expect, type Page } from '@playwright/test'

export async function signIn(page: Page, password = process.env.E2E_PASSWORD ?? '') {
  await page.goto('/')
  await page.getByLabel('Email').fill('admin@example.com')
  await page.getByLabel('Password').fill(password)
  await page.keyboard.press('Enter')
}

export async function expectAccessible(page: Page) {
  const { violations } = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
    .analyze()
  const found = violations.map((rule) => `${rule.id}: ${rule.nodes.map((node) => node.target.join(' ')).join(', ')}`)
  expect(found).toEqual([])
}

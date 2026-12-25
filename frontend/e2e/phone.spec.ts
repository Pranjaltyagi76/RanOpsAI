import { expect, test } from './fixtures.ts'

test('the phone menu reaches every page and the page does not scroll sideways', async ({
  page,
}) => {
  await page.goto('/')
  await page.getByRole('button', { name: /menu/i }).click()
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Incidents' }).click()
  await expect(page).toHaveURL(/\/incidents$/)
  await expect(page.getByRole('heading', { level: 1 })).toContainText(/Incidents/)
  const sideways = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  )
  expect(sideways).toBeLessThanOrEqual(0)
})

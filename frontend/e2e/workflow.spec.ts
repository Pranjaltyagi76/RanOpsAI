/**
 * The acceptance test of RANOps_AI_PROJECT.md §16, without an API key: simulate a backhaul
 * fault, inspect the telemetry, detect, open the incident, investigate, reveal the scores, run a
 * benchmark, and open both reports.
 */
import { expect, test } from './fixtures.ts'

const SLOW = { timeout: 120_000 }

test('a visitor goes from a simulated fault to a scored diagnosis and a report', async ({
  page,
}) => {
  await page.goto('/simulations/new')
  await page.getByRole('combobox', { name: /^Scenario/ }).selectOption('backhaul_degradation')
  await page.getByRole('combobox', { name: /^Target/ }).selectOption({ label: 'LINK-BH-01' })
  await page.getByRole('spinbutton', { name: /^Seed/ }).fill('10001')
  await page.getByRole('button', { name: 'Start simulation' }).click()

  await expect(page).toHaveURL(/\/simulations\/[0-9a-f-]{36}/)
  const runUrl = page.url()
  // Nothing on the page may give the fault away before the scores are revealed.
  await expect(page.getByRole('button', { name: 'Detect anomalies' })).toBeVisible(SLOW)
  await expect(page.getByText('Completed').first()).toBeVisible()
  await expect(page.locator('main')).not.toContainText(/backhaul degradation/i)

  await page.getByRole('button', { name: 'Detect anomalies' }).click()
  const incident = page.getByRole('link', { name: /INC-\d{4}/ }).first()
  await expect(incident).toBeVisible(SLOW)

  await page.getByRole('link', { name: /Show charts of/ }).first().click()
  await expect(page).toHaveURL(/\?component=/)
  await expect(page.locator('.recharts-surface').first()).toBeVisible()

  await incident.click()
  await expect(page).toHaveURL(/\/incidents\/[0-9a-f-]{36}/)
  await page.getByRole('button', { name: 'Investigate' }).click()
  await expect(page.getByText(/Evidence score/)).toBeVisible(SLOW)

  const incidentReport = await page.getByRole('link', { name: /Open report/ }).getAttribute('href')
  const report = await page.request.get(incidentReport!)
  expect(report.status()).toBe(200)
  expect(await report.text()).toContain('INC-0001')

  await page.goto(runUrl)
  const waiting = page.getByText('Investigate every incident first')
  if (await waiting.isVisible()) {
    // A second incident: investigate the rest the same way.
    for (const link of await waiting.getByRole('link').all()) {
      await link.click()
      await page.getByRole('button', { name: 'Investigate' }).click()
      await expect(page.getByText(/Evidence score/)).toBeVisible(SLOW)
      await page.goto(runUrl)
    }
  }
  await page.getByRole('button', { name: 'Reveal the answer' }).click()
  await expect(page.getByRole('region', { name: 'Score' })).toContainText(
    /backhaul/i,
    SLOW,
  )

  await page.goto('/benchmarks')
  await page.getByRole('button', { name: 'Run benchmark' }).click()
  await expect(page).toHaveURL(/\/benchmarks\/[0-9a-f-]{36}/)
  const benchmarkReport = page.getByRole('link', { name: /Open report/ })
  await expect(benchmarkReport).toBeVisible({ timeout: 170_000 })
  expect((await page.request.get((await benchmarkReport.getAttribute('href'))!)).status()).toBe(
    200,
  )
})

test('an unknown address shows the not-found page', async ({ page }) => {
  await page.goto('/no-such-page')
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  await expect(page.getByRole('link', { name: /dashboard|home/i }).first()).toBeVisible()
})

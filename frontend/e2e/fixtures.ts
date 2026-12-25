import { expect, test as base } from '@playwright/test'

// Asked for before they exist: the API answers 404 and the page offers to create them.
const NOT_YET = /\/api\/v1\/(incidents\/[^/]+\/investigation|simulations\/[^/]+\/evaluation)$/

/** Every test fails on a page error or an unexpected failed request, such as a CORS refusal. */
export const test = base.extend<{ problems: string[] }>({
  problems: [
    async ({ page }, use) => {
      const problems: string[] = []
      page.on('console', (message) => {
        // A failed response shows here too; the response check below decides about those.
        if (message.type() === 'error' && !message.text().startsWith('Failed to load resource'))
          problems.push(`console: ${message.text()}`)
      })
      page.on('pageerror', (error) => problems.push(`page: ${error.message}`))
      page.on('requestfailed', (request) =>
        problems.push(`request: ${request.url()} ${request.failure()?.errorText}`),
      )
      page.on('response', (response) => {
        const path = new URL(response.url()).pathname
        const expected = response.status() === 404 && NOT_YET.test(path)
        if (response.status() >= 400 && !expected) problems.push(`${response.status()}: ${path}`)
      })
      await use(problems)
      expect(problems).toEqual([])
    },
    { auto: true },
  ],
})

export { expect }

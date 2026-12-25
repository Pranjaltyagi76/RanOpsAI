/**
 * Browser tests of the built app against a real backend (RANOps_AI_PROJECT.md §16).
 *
 *   E2E_DATABASE_URL=postgresql+psycopg://… npm run e2e
 *
 * The database must be empty or a test one: the backend migrates and seeds it, and the tests
 * add runs to it. E2E_PYTHON is the Python with the backend's requirements (default: python).
 * The tests use the installed Google Chrome, so no browser download is needed.
 */
import { defineConfig, devices } from '@playwright/test'

const API_PORT = 8010
const WEB_PORT = 4174
const python = process.env.E2E_PYTHON ?? 'python'
const database = process.env.E2E_DATABASE_URL
if (!database) throw new Error('Set E2E_DATABASE_URL to a test database first.')

export default defineConfig({
  testDir: './e2e',
  timeout: 180_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  forbidOnly: !!process.env.CI,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    channel: 'chrome',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [
    {
      name: 'desktop',
      use: { ...devices['Desktop Chrome'], channel: 'chrome' },
      testIgnore: /phone\.spec\.ts/,
    },
    {
      name: 'phone',
      use: { ...devices['Pixel 7'], channel: 'chrome' },
      testMatch: /phone\.spec\.ts/,
    },
  ],
  webServer: [
    {
      name: 'backend',
      cwd: '../backend',
      command: `"${python}" -m alembic upgrade head && "${python}" -m scripts.seed && "${python}" -m uvicorn app.main:app --port ${API_PORT}`,
      url: `http://localhost:${API_PORT}/health/ready`,
      timeout: 120_000,
      reuseExistingServer: false,
      env: {
        APP_ENV: 'test',
        AI_PROVIDER: 'demo',
        DATABASE_URL: database,
        DIRECT_DATABASE_URL: database,
        CORS_ORIGINS: `http://localhost:${WEB_PORT}`,
        LOG_LEVEL: 'WARNING',
      },
    },
    {
      name: 'frontend',
      command: `npm run build && npx vite preview --port ${WEB_PORT} --strictPort`,
      url: `http://localhost:${WEB_PORT}`,
      timeout: 180_000,
      reuseExistingServer: false,
      env: { VITE_API_BASE_URL: `http://localhost:${API_PORT}` },
    },
  ],
})

/**
 * Records the README demo: a first visit, the finished example, then a new run of one's own.
 *
 *   node scripts/record-demo.mjs [app address]      (default http://localhost:5173)
 *
 * Needs the app and its backend running, with the showcase seeded
 * (`python -m scripts.seed --showcase`). Writes docs/demo/demo.webm (not committed); turn it into
 * the GIF the README shows (1.6 times faster, 5 frames a second, 800 px wide, 64 colours) with
 * ffmpeg, from the repository root:
 *
 *   $f = "setpts=PTS/1.6,fps=5,scale=800:-1:flags=lanczos"
 *   ffmpeg -y -i docs/demo/demo.webm -vf "$f,palettegen=max_colors=64:stats_mode=diff" docs/demo/palette.png
 *   ffmpeg -y -i docs/demo/demo.webm -i docs/demo/palette.png -lavfi "$f[v];[v][1:v]paletteuse=dither=none:diff_mode=rectangle" docs/demo.gif
 */
import { chromium } from '@playwright/test'
import { mkdir, readdir, rename, rm } from 'node:fs/promises'
import { join } from 'node:path'

const app = process.argv[2] ?? 'http://localhost:5173'
const out = join(import.meta.dirname, '..', '..', 'docs', 'demo')
const size = { width: 1280, height: 800 }

await rm(out, { recursive: true, force: true })
await mkdir(out, { recursive: true })
const browser = await chromium.launch({ channel: 'chrome' })
const context = await browser.newContext({
  viewport: size,
  colorScheme: 'dark',
  recordVideo: { dir: out, size },
})
const page = await context.newPage()
const pause = (ms) => page.waitForTimeout(ms)
const scroll = async (pixels, steps = 10) => {
  for (let i = 0; i < steps; i += 1) {
    await page.mouse.wheel(0, pixels / steps)
    await pause(60)
  }
}

// 1. A first visit: the dashboard features the finished example.
await page.goto(app)
await page.getByText('See a finished example first').waitFor()
await pause(2500)

// 2. The example: its incident, the diagnosis, and the score.
await page.getByRole('link', { name: /Open the example/ }).click()
await page.getByRole('heading', { name: 'Score' }).waitFor()
await pause(1200)
await page.mouse.move(640, 400)
await scroll(900)
await pause(1500)
await page.getByRole('link', { name: /INC-0001/ }).first().click()
await page.getByText(/Evidence score/).waitFor()
await pause(1500)
await scroll(700)
await pause(2000)

// 3. A run of one's own: inject a fault, detect it.
await page.goto(`${app}/simulations/new`)
await page.getByRole('combobox', { name: /^Scenario/ }).waitFor()
await pause(800)
await page.getByRole('combobox', { name: /^Scenario/ }).selectOption('ru_failure')
await pause(1200)
await page.getByRole('button', { name: 'Start simulation' }).click()
await page.getByRole('button', { name: 'Detect anomalies' }).waitFor({ timeout: 60_000 })
await pause(1200)
await page.getByRole('button', { name: 'Detect anomalies' }).click()
await page.getByRole('link', { name: /INC-\d{4}/ }).first().waitFor({ timeout: 60_000 })
await pause(2500)

await context.close()
await browser.close()
const [video] = (await readdir(out)).filter((name) => name.endsWith('.webm'))
await rename(join(out, video), join(out, 'demo.webm'))
console.log(join(out, 'demo.webm'))

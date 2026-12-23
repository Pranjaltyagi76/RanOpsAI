const DATE_TIME = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

export const formatDateTime = (iso: string) => DATE_TIME.format(new Date(iso))

/** Clock time inside a simulation. Simulated time is UTC, whatever the viewer's time zone. */
export const formatSimTime = (time: string | number) => new Date(time).toISOString().slice(11, 16)

const MINUTE = 60_000

/** Ticks on round clock times, about six per chart. Times are epoch milliseconds. */
export function timeTicks(start: number, end: number): number[] {
  const minutes = (end - start) / MINUTE
  const step = ([10, 30, 60, 120].find((size) => minutes / size <= 6.5) ?? 240) * MINUTE
  const first = Math.ceil(start / step) * step
  return Array.from({ length: Math.floor((end - first) / step) + 1 }, (_, i) => first + i * step)
}

export function formatDuration(points: number, intervalSeconds: number): string {
  const minutes = (points * intervalSeconds) / 60
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  return [hours && `${hours} h`, rest && `${rest} min`].filter(Boolean).join(' ')
}

const NUMBER = new Intl.NumberFormat('en-US', { maximumSignificantDigits: 5 })
const SMALL_NUMBER = new Intl.NumberFormat('en-US', { maximumSignificantDigits: 3 })

export const formatNumber = (value: number) =>
  (Math.abs(value) < 1 ? SMALL_NUMBER : NUMBER).format(value)

const SHARE = new Intl.NumberFormat('en-US', { maximumFractionDigits: 1 })

/** 0.973 → `97.3 %`; null, when there was nothing to judge → `–` */
export const formatShare = (share: number | null) =>
  share === null ? '–' : `${SHARE.format(share * 100)} %`

const ACRONYMS = new Set(['du', 'kpi', 'ru'])

/** `upstream_congestion` → `Upstream congestion`, `ru_failure` → `RU failure` */
export function readable(name: string): string {
  const words = name
    .split('_')
    .map((word) => (ACRONYMS.has(word) ? word.toUpperCase() : word))
    .join(' ')
  return words.charAt(0).toUpperCase() + words.slice(1)
}

/** Mirrors backend `app/api/v1/ai.py`. */

export interface AiStatus {
  /** False: no provider is set up. */
  enabled: boolean
  provider: 'demo' | 'gemini' | 'groq'
  model: string | null
  daily_cap: number
  remaining_today: number
}

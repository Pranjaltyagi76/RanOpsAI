/** Mirrors backend `app/api/health.py` and `app/schemas/common.py`. */

export interface HealthResponse {
  status: 'ok'
  app: string
  version: string
  environment: 'development' | 'test' | 'production'
  demo_mode: boolean
  ai_provider: 'demo' | 'gemini' | 'groq'
}

export interface ReadinessResponse {
  status: 'ok'
  database: 'ok'
}

export interface Page<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

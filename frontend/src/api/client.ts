import type { ApiErrorBody, Environment, Flag, FlagInput } from './types'

const BASE_URL = '/api/v1'

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details: Record<string, unknown>
  readonly requestId?: string

  constructor(status: number, body: ApiErrorBody['error']) {
    super(body.message)
    this.name = 'ApiError'
    this.status = status
    this.code = body.code
    this.details = body.details ?? {}
    this.requestId = body.request_id ?? undefined
  }

  /** Field-level validation messages (from 422 `details.fields`), keyed by field name. */
  get fieldErrors(): Record<string, string> {
    const fields = this.details.fields
    return fields && typeof fields === 'object' ? (fields as Record<string, string>) : {}
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      ...init,
      headers: { 'Content-Type': 'application/json', ...init?.headers },
    })
  } catch {
    throw new ApiError(0, {
      code: 'network_error',
      message: 'Could not reach the server. Check your connection and try again.',
      details: {},
    })
  }

  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as ApiErrorBody | null
    throw new ApiError(
      response.status,
      body?.error ?? {
        code: 'http_error',
        message: `Request failed with status ${response.status}.`,
        details: {},
      },
    )
  }
  return (await response.json()) as T
}

export const listEnvironments = () => request<Environment[]>('/environments')

export const listFlags = () => request<Flag[]>('/flags')

export const getFlag = (key: string) => request<Flag>(`/flags/${encodeURIComponent(key)}`)

export const createFlag = (input: FlagInput) =>
  request<Flag>('/flags', { method: 'POST', body: JSON.stringify(input) })

export const toggleFlag = (key: string, environment: string, enabled: boolean, version: number) =>
  request<Flag>(
    `/flags/${encodeURIComponent(key)}/environments/${encodeURIComponent(environment)}`,
    { method: 'PATCH', body: JSON.stringify({ enabled, version }) },
  )

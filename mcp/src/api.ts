/** Thin client for the Feature Flag Manager Admin API. The MCP server never touches the DB. */

export const AGENT_ACTOR = 'mcp-agent'

export interface FlagState {
  enabled: boolean
  version: number
  updated_at: string
}

export interface Flag {
  key: string
  name: string
  description: string
  created_at: string
  updated_at: string
  states: Record<string, FlagState>
}

export class FlagsApiError extends Error {
  readonly status: number
  readonly code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.name = 'FlagsApiError'
    this.status = status
    this.code = code
  }
}

type FetchLike = (url: string, init?: RequestInit) => Promise<Response>

export function createApiClient(baseUrl: string, fetchImpl: FetchLike = fetch) {
  const root = baseUrl.replace(/\/+$/, '')

  async function request<T>(path: string, init?: RequestInit): Promise<T> {
    let response: Response
    try {
      response = await fetchImpl(`${root}${path}`, {
        ...init,
        headers: { 'Content-Type': 'application/json', 'X-Actor': AGENT_ACTOR },
      })
    } catch {
      throw new FlagsApiError(0, 'api_unreachable', `Flags API is unreachable at ${root}`)
    }
    if (!response.ok) {
      const body = (await response.json().catch(() => null)) as {
        error?: { code?: string; message?: string }
      } | null
      throw new FlagsApiError(
        response.status,
        body?.error?.code ?? 'http_error',
        body?.error?.message ?? `Request failed with status ${response.status}`,
      )
    }
    return (await response.json()) as T
  }

  return {
    listFlags: () => request<Flag[]>('/flags'),
    getFlag: (key: string) => request<Flag>(`/flags/${encodeURIComponent(key)}`),
    toggleFlag: (key: string, environment: string, enabled: boolean, version: number) =>
      request<Flag>(
        `/flags/${encodeURIComponent(key)}/environments/${encodeURIComponent(environment)}`,
        { method: 'PATCH', body: JSON.stringify({ enabled, version }) },
      ),
  }
}

export type FlagsApi = ReturnType<typeof createApiClient>

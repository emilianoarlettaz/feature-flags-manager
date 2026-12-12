export interface Environment {
  key: string
  name: string
}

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

export interface FlagInput {
  key: string
  name: string
  description: string
}

/** Error envelope returned by every API error response. */
export interface ApiErrorBody {
  error: {
    code: string
    message: string
    details: Record<string, unknown>
    request_id?: string | null
  }
}

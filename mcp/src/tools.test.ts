import { describe, expect, it, vi } from 'vitest'
import { createApiClient } from './api.js'
import {
  handleGetFlag,
  handleListFlags,
  handleToggleFlag,
  toggleFlagInput,
} from './tools.js'

const BASE = 'http://flags.test/api/v1'

function flag(enabled = false, version = 2) {
  return {
    key: 'new-checkout',
    name: 'New checkout',
    description: '',
    created_at: '2026-12-12T10:00:00Z',
    updated_at: '2026-12-12T10:00:00Z',
    states: {
      dev: { enabled, version, updated_at: '2026-12-12T10:00:00Z' },
      prod: { enabled, version, updated_at: '2026-12-12T10:00:00Z' },
    },
  }
}

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const textOf = (result: { content: Array<{ type: string; text?: string }> }) =>
  result.content.map((c) => c.text ?? '').join('\n')

describe('toggle_flag', () => {
  it('rejects prod toggles without confirm and does not call the API', async () => {
    const fetchImpl = vi.fn()
    const api = createApiClient(BASE, fetchImpl)

    const result = await handleToggleFlag(api, {
      key: 'new-checkout',
      environment: 'prod',
      enabled: true,
    })

    expect(result.isError).toBe(true)
    expect(textOf(result)).toMatch(/confirm: true/)
    expect(fetchImpl).not.toHaveBeenCalled()
  })

  it('reads the current version, then PATCHes with the agent actor', async () => {
    const fetchImpl = vi.fn(async (_url: string, init?: RequestInit) => {
      if (!init?.method || init.method === 'GET') return json(flag(false, 2))
      return json(flag(true, 3))
    })
    const api = createApiClient(BASE, fetchImpl)

    const result = await handleToggleFlag(api, {
      key: 'new-checkout',
      environment: 'prod',
      enabled: true,
      confirm: true,
    })

    expect(result.isError).toBeFalsy()
    expect(textOf(result)).toContain('new-checkout is now ON in prod')
    const [url, init] = fetchImpl.mock.calls[1]
    expect(url).toBe(`${BASE}/flags/new-checkout/environments/prod`)
    expect(init?.method).toBe('PATCH')
    expect(JSON.parse(String(init?.body))).toEqual({ enabled: true, version: 2 })
    expect(new Headers(init?.headers).get('X-Actor')).toBe('mcp-agent')
  })

  it('turns an API conflict into a tool error', async () => {
    const fetchImpl = vi.fn(async (_url: string, init?: RequestInit) => {
      if (!init?.method || init.method === 'GET') return json(flag(false, 2))
      return json(
        { error: { code: 'version_conflict', message: 'Flag was modified', details: {} } },
        409,
      )
    })
    const api = createApiClient(BASE, fetchImpl)

    const result = await handleToggleFlag(api, {
      key: 'new-checkout',
      environment: 'dev',
      enabled: true,
    })

    expect(result.isError).toBe(true)
    expect(textOf(result)).toContain('version_conflict')
  })

  it('validates the key format in its input schema', () => {
    const parsed = toggleFlagInput.safeParse({ key: 'Bad Key', environment: 'dev', enabled: true })
    expect(parsed.success).toBe(false)
  })
})

describe('read tools', () => {
  it('lists flags', async () => {
    const api = createApiClient(BASE, vi.fn(async () => json([flag(true, 5)])))
    const result = await handleListFlags(api)
    expect(JSON.parse(textOf(result))[0].key).toBe('new-checkout')
  })

  it('returns a readable error when the API is unreachable', async () => {
    const api = createApiClient(
      BASE,
      vi.fn(async () => {
        throw new TypeError('fetch failed')
      }),
    )

    const result = await handleGetFlag(api, { key: 'new-checkout' })

    expect(result.isError).toBe(true)
    expect(textOf(result)).toContain(`Flags API is unreachable at ${BASE}`)
  })
})

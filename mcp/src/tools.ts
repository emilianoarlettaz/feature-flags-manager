import type { CallToolResult } from '@modelcontextprotocol/sdk/types.js'
import { z } from 'zod'
import { FlagsApiError, type FlagsApi } from './api.js'

// Mirrors backend/app/domain/validation.py. The API re-validates everything.
const FLAG_KEY = z
  .string()
  .min(3)
  .max(64)
  .regex(/^[a-z0-9]+(-[a-z0-9]+)*$/, 'lowercase letters, digits and single hyphens')
const ENVIRONMENT_KEY = z.string().regex(/^[a-z0-9-]{1,32}$/)

/** Environments where an agent must explicitly confirm a change. */
export const PROTECTED_ENVIRONMENTS = new Set(['prod'])

export const getFlagShape = { key: FLAG_KEY.describe('Flag key, e.g. "new-checkout"') }
export const toggleFlagShape = {
  key: FLAG_KEY.describe('Flag key, e.g. "new-checkout"'),
  environment: ENVIRONMENT_KEY.describe('Environment key: "dev" or "prod"'),
  enabled: z.boolean().describe('true to turn the flag on, false to turn it off'),
  confirm: z
    .boolean()
    .optional()
    .describe('Required (true) to change a protected environment such as prod'),
}
export const getFlagInput = z.object(getFlagShape)
export const toggleFlagInput = z.object(toggleFlagShape)

const ok = (text: string): CallToolResult => ({ content: [{ type: 'text', text }] })
const fail = (text: string): CallToolResult => ({ content: [{ type: 'text', text }], isError: true })

function toToolError(err: unknown): CallToolResult {
  if (err instanceof FlagsApiError) return fail(`${err.code}: ${err.message}`)
  return fail(`unexpected_error: ${err instanceof Error ? err.message : String(err)}`)
}

export async function handleListFlags(api: FlagsApi): Promise<CallToolResult> {
  try {
    return ok(JSON.stringify(await api.listFlags(), null, 2))
  } catch (err) {
    return toToolError(err)
  }
}

export async function handleGetFlag(
  api: FlagsApi,
  { key }: z.infer<typeof getFlagInput>,
): Promise<CallToolResult> {
  try {
    return ok(JSON.stringify(await api.getFlag(key), null, 2))
  } catch (err) {
    return toToolError(err)
  }
}

export async function handleToggleFlag(
  api: FlagsApi,
  { key, environment, enabled, confirm }: z.infer<typeof toggleFlagInput>,
): Promise<CallToolResult> {
  if (PROTECTED_ENVIRONMENTS.has(environment) && confirm !== true) {
    return fail(
      `Refusing to change "${key}" in ${environment} without explicit confirmation. ` +
        `Ask the user to confirm, then call toggle_flag again with confirm: true.`,
    )
  }
  try {
    const current = await api.getFlag(key)
    const state = current.states[environment]
    if (!state) return fail(`environment_not_found: Environment '${environment}' does not exist.`)

    const updated = await api.toggleFlag(key, environment, enabled, state.version)
    const next = updated.states[environment]
    return ok(
      `${key} is now ${next.enabled ? 'ON' : 'OFF'} in ${environment} (version ${next.version}).`,
    )
  } catch (err) {
    return toToolError(err)
  }
}

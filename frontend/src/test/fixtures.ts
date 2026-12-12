import type { Environment, Flag } from '../api/types'

export const environments: Environment[] = [
  { key: 'dev', name: 'Development' },
  { key: 'prod', name: 'Production' },
]

const now = '2026-12-12T10:00:00Z'

export function makeFlag(overrides: Partial<Flag> = {}): Flag {
  return {
    key: 'new-checkout',
    name: 'New checkout',
    description: 'Redesigned checkout flow',
    created_at: now,
    updated_at: now,
    states: {
      dev: { enabled: false, version: 1, updated_at: now },
      prod: { enabled: false, version: 1, updated_at: now },
    },
    ...overrides,
  }
}

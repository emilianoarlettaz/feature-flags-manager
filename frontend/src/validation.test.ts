import { describe, expect, it } from 'vitest'
import { validateFlagKey } from './validation'

describe('validateFlagKey', () => {
  it.each(['new-checkout', 'abc', 'a1-b2', 'a'.repeat(64)])('accepts %s', (key) => {
    expect(validateFlagKey(key)).toBeNull()
  })

  it('requires a key', () => {
    expect(validateFlagKey('')).toBe('Key is required.')
  })

  it.each(['ab', 'a'.repeat(65)])('rejects bad length: %s', (key) => {
    expect(validateFlagKey(key)).toBe('Use 3–64 characters.')
  })

  it.each(['New Checkout', '-abc', 'abc-', 'a--b', 'a_b'])('rejects format: %s', (key) => {
    expect(validateFlagKey(key)).toBe('Use lowercase letters, numbers and single hyphens.')
  })
})

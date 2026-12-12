/** Mirrors the backend rules (backend/app/domain/validation.py). The server stays authoritative. */
export const FLAG_KEY_PATTERN = /^[a-z0-9]+(-[a-z0-9]+)*$/
export const KEY_MIN_LENGTH = 3
export const KEY_MAX_LENGTH = 64
export const NAME_MAX_LENGTH = 100
export const DESCRIPTION_MAX_LENGTH = 500

export function validateFlagKey(key: string): string | null {
  if (!key) return 'Key is required.'
  if (key.length < KEY_MIN_LENGTH || key.length > KEY_MAX_LENGTH) return 'Use 3–64 characters.'
  if (!FLAG_KEY_PATTERN.test(key)) return 'Use lowercase letters, numbers and single hyphens.'
  return null
}

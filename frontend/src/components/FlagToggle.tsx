import Switch from '@mui/material/Switch'
import { useOptimistic, useTransition } from 'react'
import { ApiError, toggleFlag } from '../api/client'
import type { Environment, Flag } from '../api/types'

export const CONFLICT_MESSAGE = 'This flag was changed elsewhere. Showing the latest value.'

interface FlagToggleProps {
  flag: Flag
  environment: Environment
  onUpdated: (flag: Flag) => void
  onError: (message: string) => void
}

export function FlagToggle({ flag, environment, onUpdated, onError }: FlagToggleProps) {
  const state = flag.states[environment.key]
  const [isPending, startTransition] = useTransition()
  // Shows the requested value immediately; React reverts it automatically if the
  // transition ends without the parent's `flag` prop changing (i.e. the request failed).
  const [optimisticEnabled, setOptimisticEnabled] = useOptimistic(state?.enabled ?? false)

  if (!state) return null

  const handleChange = (enabled: boolean) => {
    startTransition(async () => {
      setOptimisticEnabled(enabled)
      try {
        const updated = await toggleFlag(flag.key, environment.key, enabled, state.version)
        startTransition(() => onUpdated(updated))
      } catch (err) {
        const current = err instanceof ApiError ? err.details.current : undefined
        if (err instanceof ApiError && err.status === 409 && current) {
          startTransition(() => onUpdated(current as Flag))
          onError(CONFLICT_MESSAGE)
        } else {
          onError(err instanceof Error ? err.message : 'Could not update the flag.')
        }
      }
    })
  }

  return (
    <Switch
      checked={optimisticEnabled}
      disabled={isPending}
      onChange={(_, checked) => handleChange(checked)}
      slotProps={{
        input: {
          role: 'switch',
          'aria-label': `Toggle ${flag.key} in ${environment.name}`,
        },
      }}
    />
  )
}

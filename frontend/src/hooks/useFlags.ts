import { useCallback, useEffect, useState } from 'react'
import { ApiError, listEnvironments, listFlags } from '../api/client'
import type { Environment, Flag } from '../api/types'

type Status = 'loading' | 'error' | 'ready'

export function useFlags() {
  const [flags, setFlags] = useState<Flag[]>([])
  const [environments, setEnvironments] = useState<Environment[]>([])
  const [status, setStatus] = useState<Status>('loading')
  const [error, setError] = useState<ApiError | null>(null)

  const load = useCallback(async () => {
    try {
      const [envs, items] = await Promise.all([listEnvironments(), listFlags()])
      setEnvironments(envs)
      setFlags(items)
      setError(null)
      setStatus('ready')
    } catch (err) {
      setError(err instanceof ApiError ? err : null)
      setStatus('error')
    }
  }, [])

  useEffect(() => {
    // Fetching is synchronizing with an external system; state is only set after the await.
    // oxlint-disable-next-line react/set-state-in-effect
    void load()
  }, [load])

  const reload = useCallback(async () => {
    setStatus('loading')
    await load()
  }, [load])

  const replaceFlag = useCallback((flag: Flag) => {
    setFlags((current) => current.map((f) => (f.key === flag.key ? flag : f)))
  }, [])

  const addFlag = useCallback((flag: Flag) => {
    setFlags((current) => [...current, flag].sort((a, b) => a.key.localeCompare(b.key)))
  }, [])

  return { flags, environments, status, error, reload, replaceFlag, addFlag }
}

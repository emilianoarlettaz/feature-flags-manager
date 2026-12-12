import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { useState } from 'react'
import { describe, expect, it } from 'vitest'
import type { Flag } from '../api/types'
import { environments, makeFlag } from '../test/fixtures'
import { API, apiError, server } from '../test/server'
import { FlagToggle } from './FlagToggle'
import { StatusAnnouncer } from './StatusAnnouncer'

const prod = environments[1]

function Harness({ initial }: { initial: Flag }) {
  const [flag, setFlag] = useState(initial)
  const [message, setMessage] = useState<string | null>(null)
  return (
    <>
      <FlagToggle flag={flag} environment={prod} onUpdated={setFlag} onError={setMessage} />
      <StatusAnnouncer message={message} severity="error" onClose={() => setMessage(null)} />
    </>
  )
}

const toggleUrl = `${API}/flags/new-checkout/environments/prod`

describe('FlagToggle', () => {
  it('has an accessible name that includes flag and environment', () => {
    render(<Harness initial={makeFlag()} />)
    expect(
      screen.getByRole('switch', { name: 'Toggle new-checkout in Production' }),
    ).not.toBeChecked()
  })

  it('toggles and keeps the new value on success', async () => {
    let body: unknown
    server.use(
      http.patch(toggleUrl, async ({ request }) => {
        body = await request.json()
        const flag = makeFlag()
        return HttpResponse.json({
          ...flag,
          states: { ...flag.states, prod: { ...flag.states.prod, enabled: true, version: 2 } },
        })
      }),
    )
    render(<Harness initial={makeFlag()} />)

    await userEvent.click(screen.getByRole('switch'))

    await waitFor(() => expect(screen.getByRole('switch')).toBeChecked())
    expect(body).toEqual({ enabled: true, version: 1 })
  })

  it('reverts and announces the error on failure', async () => {
    server.use(http.patch(toggleUrl, () => apiError(500, 'internal_error', 'Something broke')))
    render(<Harness initial={makeFlag()} />)

    await userEvent.click(screen.getByRole('switch'))

    expect(await screen.findByRole('status')).toHaveTextContent('Something broke')
    // The optimistic value reverts once the transition settles.
    await waitFor(() => expect(screen.getByRole('switch')).not.toBeChecked())
    expect(screen.getByRole('switch')).toBeEnabled()
  })

  it('shows the latest value when the flag changed elsewhere', async () => {
    const latest = makeFlag()
    latest.states.prod = { ...latest.states.prod, enabled: true, version: 3 }
    server.use(
      http.patch(toggleUrl, () =>
        apiError(409, 'version_conflict', 'Modified', { current: latest }),
      ),
    )
    render(<Harness initial={makeFlag()} />)

    // The user wanted it on; someone else turned it on (v3) first. Clicking again from a
    // stale v1 must surface the conflict and show the server's value.
    await userEvent.click(screen.getByRole('switch'))

    expect(await screen.findByRole('status')).toHaveTextContent(/changed elsewhere/i)
    expect(screen.getByRole('switch')).toBeChecked()
  })
})

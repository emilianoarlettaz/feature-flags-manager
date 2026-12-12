import {
  render,
  screen,
  waitFor,
  waitForElementToBeRemoved,
  within,
} from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'
import App from './App'
import { makeFlag } from './test/fixtures'
import { API, apiError, server } from './test/server'

describe('App flag list', () => {
  it('shows a loading indicator while fetching', () => {
    render(<App />)
    expect(screen.getByRole('progressbar')).toBeInTheDocument()
  })

  it('renders flags and one column per environment', async () => {
    render(<App />)
    const table = await screen.findByRole('table', { name: /feature flags/i })
    expect(within(table).getByRole('columnheader', { name: 'Development' })).toBeInTheDocument()
    expect(within(table).getByRole('columnheader', { name: 'Production' })).toBeInTheDocument()
    expect(within(table).getByText('new-checkout')).toBeInTheDocument()
    expect(within(table).getByText('Redesigned checkout flow')).toBeInTheDocument()
  })

  it('shows an empty state when there are no flags', async () => {
    server.use(http.get(`${API}/flags`, () => HttpResponse.json([])))
    render(<App />)
    expect(await screen.findByText(/no flags yet/i)).toBeInTheDocument()
  })

  it('shows an error with a working retry button', async () => {
    let calls = 0
    server.use(
      http.get(`${API}/flags`, () => {
        calls += 1
        return calls === 1
          ? apiError(500, 'internal_error', 'Something broke')
          : HttpResponse.json([])
      }),
    )
    render(<App />)

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent(/could not load flags/i)
    await userEvent.click(within(alert).getByRole('button', { name: /retry/i }))

    expect(await screen.findByText(/no flags yet/i)).toBeInTheDocument()
  })

  it('creates a flag from the dialog and announces it', async () => {
    const created = makeFlag({ key: 'dark-mode', name: 'Dark mode', description: '' })
    server.use(http.post(`${API}/flags`, () => HttpResponse.json(created, { status: 201 })))
    render(<App />)
    await screen.findByRole('table', { name: /feature flags/i })

    await userEvent.click(screen.getByRole('button', { name: /new flag/i }))
    await userEvent.type(screen.getByLabelText(/^key/i), 'dark-mode')
    await userEvent.type(screen.getByLabelText(/^name/i), 'Dark mode')
    await userEvent.click(screen.getByRole('button', { name: /create flag/i }))

    expect(await screen.findByRole('status')).toHaveTextContent('Flag dark-mode created.')
    const table = screen.getByRole('table', { name: /feature flags/i })
    expect(within(table).getByText('dark-mode')).toBeInTheDocument()
  })

  it('starts the create dialog fresh after cancelling it', async () => {
    render(<App />)
    await screen.findByRole('table', { name: /feature flags/i })

    await userEvent.click(screen.getByRole('button', { name: /new flag/i }))
    await userEvent.type(screen.getByLabelText(/^key/i), 'Bad Key')
    await userEvent.click(screen.getByRole('button', { name: /create flag/i }))
    await waitFor(() =>
      expect(screen.getByLabelText(/^key/i)).toHaveAttribute('aria-invalid', 'true'),
    )
    await userEvent.click(screen.getByRole('button', { name: /cancel/i }))
    await waitForElementToBeRemoved(() => screen.queryByRole('dialog'))

    await userEvent.click(screen.getByRole('button', { name: /new flag/i }))

    expect(screen.getByLabelText(/^key/i)).toHaveValue('')
    expect(screen.getByLabelText(/^key/i)).toHaveAttribute('aria-invalid', 'false')
  })
})

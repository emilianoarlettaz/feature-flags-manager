import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'
import { makeFlag } from '../test/fixtures'
import { API, apiError, server } from '../test/server'
import { CreateFlagDialog } from './CreateFlagDialog'

function renderDialog() {
  const onCreated = vi.fn()
  const onClose = vi.fn()
  render(<CreateFlagDialog open onClose={onClose} onCreated={onCreated} />)
  return { onCreated, onClose }
}

async function fill(key: string, name = 'New checkout') {
  await userEvent.type(screen.getByLabelText(/^key/i), key)
  await userEvent.type(screen.getByLabelText(/^name/i), name)
}

const submit = () => userEvent.click(screen.getByRole('button', { name: /create flag/i }))

describe('CreateFlagDialog', () => {
  it('is an accessible dialog with a heading', () => {
    renderDialog()
    expect(screen.getByRole('dialog', { name: /new flag/i })).toBeInTheDocument()
  })

  it('shows a client-side key hint and does not call the API', async () => {
    let called = false
    server.use(
      http.post(`${API}/flags`, () => {
        called = true
        return HttpResponse.json(makeFlag(), { status: 201 })
      }),
    )
    renderDialog()

    await fill('New Checkout')
    await submit()

    // The submit action runs asynchronously: wait for its result.
    await waitFor(() =>
      expect(screen.getByLabelText(/^key/i)).toHaveAccessibleDescription(
        'Use lowercase letters, numbers and single hyphens.',
      ),
    )
    expect(screen.getByLabelText(/^key/i)).toHaveAttribute('aria-invalid', 'true')
    expect(called).toBe(false)
  })

  it('shows a 409 conflict on the key field', async () => {
    server.use(
      http.post(`${API}/flags`, () =>
        apiError(409, 'flag_already_exists', "A flag with key 'new-checkout' already exists."),
      ),
    )
    renderDialog()

    await fill('new-checkout')
    await submit()

    expect(await screen.findByText(/already exists/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/^key/i)).toHaveAttribute('aria-invalid', 'true')
  })

  it('maps 422 field errors to the matching field', async () => {
    server.use(
      http.post(`${API}/flags`, () =>
        apiError(422, 'validation_error', 'The request is invalid.', {
          fields: { name: 'String should have at most 100 characters' },
        }),
      ),
    )
    renderDialog()

    await fill('new-checkout')
    await submit()

    expect(await screen.findByText(/at most 100 characters/i)).toBeInTheDocument()
    expect(screen.getByLabelText(/^name/i)).toHaveAttribute('aria-invalid', 'true')
  })

  it('creates the flag and reports it', async () => {
    let body: unknown
    server.use(
      http.post(`${API}/flags`, async ({ request }) => {
        body = await request.json()
        return HttpResponse.json(makeFlag(), { status: 201 })
      }),
    )
    const { onCreated } = renderDialog()

    await fill('new-checkout')
    await userEvent.type(screen.getByLabelText(/description/i), 'Redesigned checkout flow')
    await submit()

    await vi.waitFor(() => expect(onCreated).toHaveBeenCalledWith(makeFlag()))
    expect(body).toEqual({
      key: 'new-checkout',
      name: 'New checkout',
      description: 'Redesigned checkout flow',
    })
  })

  it('counts the description in characters like the API, so emoji are not capped early', async () => {
    let body: { description: string } | undefined
    server.use(
      http.post(`${API}/flags`, async ({ request }) => {
        body = (await request.json()) as { description: string }
        return HttpResponse.json(makeFlag(), { status: 201 })
      }),
    )
    const { onCreated } = renderDialog()
    const emoji = '🚀'.repeat(300) // 300 characters, 600 UTF-16 code units

    await fill('new-checkout')
    await userEvent.click(screen.getByLabelText(/description/i))
    await userEvent.paste(emoji)

    expect(screen.getByText('300/500')).toBeInTheDocument()
    await submit()
    await vi.waitFor(() => expect(onCreated).toHaveBeenCalled())
    expect(body?.description).toBe(emoji)
  })

  it('rejects a description over 500 characters without calling the API', async () => {
    let called = false
    server.use(
      http.post(`${API}/flags`, () => {
        called = true
        return HttpResponse.json(makeFlag(), { status: 201 })
      }),
    )
    renderDialog()

    await fill('new-checkout')
    await userEvent.click(screen.getByLabelText(/description/i))
    await userEvent.paste('x'.repeat(501))
    await submit()

    await waitFor(() =>
      expect(screen.getByLabelText(/description/i)).toHaveAccessibleDescription(
        'Use at most 500 characters.',
      ),
    )
    expect(called).toBe(false)
  })
})

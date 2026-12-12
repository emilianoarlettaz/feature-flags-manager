import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import { environments, makeFlag } from './fixtures'

export const API = '/api/v1'

export const defaultHandlers = [
  http.get(`${API}/environments`, () => HttpResponse.json(environments)),
  http.get(`${API}/flags`, () => HttpResponse.json([makeFlag()])),
]

export const server = setupServer(...defaultHandlers)

export function apiError(status: number, code: string, message: string, details = {}) {
  return HttpResponse.json(
    { error: { code, message, details, request_id: 'req-test' } },
    { status },
  )
}

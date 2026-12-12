import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { StatusAnnouncer } from './StatusAnnouncer'

describe('StatusAnnouncer', () => {
  it('keeps a polite live region mounted before any message, then fills it', () => {
    const { rerender } = render(
      <StatusAnnouncer message={null} severity="error" onClose={() => {}} />,
    )
    // Screen readers only announce changes to a region that already exists in the DOM.
    const region = screen.getByRole('status')
    expect(region).toHaveAttribute('aria-live', 'polite')
    expect(region).toBeEmptyDOMElement()

    rerender(<StatusAnnouncer message="Something broke" severity="error" onClose={() => {}} />)

    expect(screen.getByRole('status')).toBe(region)
    expect(region).toHaveTextContent('Something broke')
  })
})

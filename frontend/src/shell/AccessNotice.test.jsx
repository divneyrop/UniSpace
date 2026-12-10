import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import AccessNotice from './AccessNotice.jsx'

describe('AccessNotice', () => {
  it('announces the reason and offers a way back to the overview', () => {
    render(
      <AccessNotice
        eyebrow="Operations"
        message="Only Institution Admins can view this."
        title="Maintenance access restricted"
      />,
    )

    expect(screen.getByRole('heading', { name: 'Maintenance access restricted' })).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('Only Institution Admins can view this.')
    expect(screen.getByRole('link', { name: 'Go to my overview' })).toHaveAttribute('href', '#/overview')
  })
})

import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import InstitutionSwitcher from './InstitutionSwitcher.jsx'

const institutions = [
  { id: 'institution-1', name: 'Uni1' },
  { id: 'institution-2', name: 'Uni2' },
]

describe('InstitutionSwitcher', () => {
  it('opens the menu and selects another institution', async () => {
    const onChange = vi.fn()
    render(
      <InstitutionSwitcher
        institutions={institutions}
        onChange={onChange}
        value="institution-1"
      />,
    )

    await userEvent.click(screen.getByRole('button', { name: /Active institution: Uni1/ }))

    const menu = screen.getByRole('listbox', { name: 'Choose an institution' })
    expect(menu).toBeInTheDocument()
    expect(screen.getByRole('option', { name: /Uni1/ })).toHaveAttribute('aria-selected', 'true')

    await userEvent.click(screen.getByRole('option', { name: /Uni2/ }))

    expect(onChange).toHaveBeenCalledWith('institution-2')
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument()
  })

  it('closes on Escape and moves focus with the arrow keys', async () => {
    render(
      <InstitutionSwitcher
        institutions={institutions}
        onChange={vi.fn()}
        value="institution-1"
      />,
    )

    const trigger = screen.getByRole('button', { name: /Active institution: Uni1/ })
    trigger.focus()
    await userEvent.keyboard('{ArrowDown}')

    expect(screen.getByRole('listbox')).toBeInTheDocument()
    expect(screen.getByRole('option', { name: /Uni1/ })).toHaveFocus()

    await userEvent.keyboard('{ArrowDown}')
    expect(screen.getByRole('option', { name: /Uni2/ })).toHaveFocus()

    await userEvent.keyboard('{Escape}')
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument()
    expect(trigger).toHaveFocus()
  })
})

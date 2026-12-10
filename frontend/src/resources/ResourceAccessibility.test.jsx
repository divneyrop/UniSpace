import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import api from '../api/client.js'
import ResourceDetailDrawer from './ResourceDetailDrawer.jsx'
import ResourceForm from './ResourceForm.jsx'

vi.mock('../api/client.js', () => ({
  default: { get: vi.fn(), patch: vi.fn(), post: vi.fn() },
}))

const building = { campus_id: 'campus-1', id: 'building-1', name: 'Annex Hall', status: 'active' }
const campus = { id: 'campus-1', name: 'Annex Campus', timezone: 'Africa/Nairobi' }

beforeEach(() => {
  api.get.mockReset()
  api.post.mockReset()
  api.patch.mockReset()
})

describe('resource dialogs and keyboard use', () => {
  it('closes the create form with Escape and returns focus to the opener', async () => {
    const opener = document.createElement('button')
    opener.textContent = 'Create resource'
    document.body.appendChild(opener)
    opener.focus()

    const onClose = vi.fn()
    const { unmount } = render(
      <ResourceForm
        buildings={[building]}
        campuses={[campus]}
        features={[]}
        onClose={onClose}
        onSaved={() => {}}
        resource={null}
        resourceTypes={[{ id: 'type-1', is_active: true, name: 'Room' }]}
      />,
    )

    const dialog = screen.getByRole('dialog')
    expect(dialog).toHaveAttribute('aria-modal', 'true')
    await waitFor(() => {
      expect(dialog.contains(document.activeElement)).toBe(true)
    })

    await userEvent.keyboard('{Escape}')
    expect(onClose).toHaveBeenCalledTimes(1)

    unmount()
    expect(document.activeElement).toBe(opener)
    opener.remove()
  })

  it('closes the drawer with Escape', async () => {
    api.get.mockResolvedValue({
      data: {
        building: { campus: campus, id: 'building-1', name: 'Annex Hall' },
        capacity: 10,
        features: [],
        id: 'resource-1',
        name: 'Annex Hall 1',
        resource_type: { name: 'Room' },
        status: 'active',
      },
    })
    const onClose = vi.fn()
    render(
      <ResourceDetailDrawer
        canManage={false}
        onClose={onClose}
        resourceId="resource-1"
        statusBusy={false}
      />,
    )

    expect(await screen.findByText('Annex Hall 1')).toBeInTheDocument()
    await userEvent.keyboard('{Escape}')
    expect(onClose).toHaveBeenCalledTimes(1)
  })
})

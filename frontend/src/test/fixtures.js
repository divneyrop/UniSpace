export const account = {
  active_institution: { id: 'institution-1', name: 'Uni1' },
  email: 'admin@unispace.test',
  first_name: 'Ada',
  id: 'user-1',
  last_name: 'Admin',
  memberships: [
    {
      campus_assignments: [],
      id: 'membership-1',
      institution: { id: 'institution-1', name: 'Uni1', status: 'active' },
      joined_at: '2026-01-05T09:00:00Z',
      role: 'institution_admin',
      status: 'active',
    },
  ],
}

export const campuses = [
  { id: 'campus-1', name: 'Main Campus', status: 'active', timezone: 'Africa/Nairobi' },
]

export const buildings = [
  { campus_id: 'campus-1', id: 'building-1', name: 'Engineering Block', status: 'active' },
]

export const resourceTypes = [
  { id: 'type-1', is_active: true, name: 'Lecture hall' },
]

export const features = [
  { id: 'feature-1', name: 'Projector' },
]

export const resources = [
  {
    building: { campus: { id: 'campus-1', name: 'Main Campus' }, id: 'building-1', name: 'Engineering Block' },
    building_id: 'building-1',
    capacity: 120,
    features: [features[0]],
    id: 'resource-1',
    name: 'Hall A',
    resource_type: resourceTypes[0],
    resource_type_id: 'type-1',
    status: 'active',
  },
]

export function list(rows) {
  return { data: { count: rows.length, next: null, results: rows } }
}

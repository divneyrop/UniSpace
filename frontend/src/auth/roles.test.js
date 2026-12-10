import { describe, expect, it } from 'vitest'
import {
  canManageCampusResources,
  canManageInstitutionCatalog,
  isRequesterRole,
  roleLabel,
  roleLabels,
} from './roles.js'

describe('role helpers', () => {
  it('labels every known role and falls back to the raw value', () => {
    expect(Object.values(roleLabels)).toEqual([
      'Institution Admin',
      'Campus Manager',
      'Lecturer',
      'Student',
    ])
    expect(roleLabel('campus_manager')).toBe('Campus Manager')
    expect(roleLabel('platform_auditor')).toBe('platform_auditor')
    expect(roleLabel(undefined)).toBe('')
  })

  it('limits catalog and campus administration to Institution Admins', () => {
    expect(canManageInstitutionCatalog('institution_admin')).toBe(true)
    expect(canManageInstitutionCatalog('campus_manager')).toBe(false)
    expect(canManageInstitutionCatalog('student')).toBe(false)
  })

  it('lets Campus Managers manage campus resources only', () => {
    expect(canManageCampusResources('institution_admin')).toBe(true)
    expect(canManageCampusResources('campus_manager')).toBe(true)
    expect(canManageCampusResources('lecturer')).toBe(false)
    expect(canManageCampusResources('student')).toBe(false)
  })

  it('gives requester screens to Lecturers and Students', () => {
    expect(isRequesterRole('lecturer')).toBe(true)
    expect(isRequesterRole('student')).toBe(true)
    expect(isRequesterRole('campus_manager')).toBe(false)
  })
})

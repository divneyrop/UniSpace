// One place for role names and the capability checks the screens use. These
// checks only shape the interface: the backend stays authoritative for every
// request, and the names mirror its permission classes.
export const roleLabels = {
  institution_admin: 'Institution Admin',
  campus_manager: 'Campus Manager',
  lecturer: 'Lecturer',
  student: 'Student',
}

export function roleLabel(role) {
  return roleLabels[role] ?? role ?? ''
}

export function isInstitutionAdmin(role) {
  return role === 'institution_admin'
}

export function isCampusManager(role) {
  return role === 'campus_manager'
}

// CanManageInstitutionCatalog: institution settings, campuses and catalog.
export function canManageInstitutionCatalog(role) {
  return isInstitutionAdmin(role)
}

// CanManageCampusResources: resources, buildings, maintenance, booking review.
export function canManageCampusResources(role) {
  return isInstitutionAdmin(role) || isCampusManager(role)
}

// Requester-side booking screens belong to Lecturers and Students.
export function isRequesterRole(role) {
  return role === 'lecturer' || role === 'student'
}

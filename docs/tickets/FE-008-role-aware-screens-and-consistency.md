# UNISPACE-FE-008 — Role-aware screens and interface consistency

Ticket ID: UNISPACE-FE-008
Status: Implemented; frontend regression suite passes
Dependency: none (frontend only; backend permissions already enforce the same rules)

## Objective

Make every screen present the same controls, labels and denied-access message
for the same role, and stop offering actions that the API will refuse.

## Problem

- `CatalogPanel` (resource types and features) had no role check, so Lecturers,
  Students and Campus Managers could reach create and activate controls for a
  catalog only Institution Admins may change (`CanManageInstitutionCatalog`).
- `HierarchyPanel` showed "Edit campus" and "Deactivate" to Campus Managers, but
  campus detail and status changes are Institution Admin only.
- Four workspaces each rendered a different denied-access layout, and the
  membership screen had no heading at all.
- Role labels appeared in four files with two capitalisations
  ("Institution admin" and "Institution Admin").
- The invitations screen had no guard of its own and relied on the navigation
  list to keep other roles out.

## Scope

- Add `src/auth/roles.js` with the role labels and the capability helpers that
  mirror the backend permission class names.
- Add `src/shell/AccessNotice.jsx` and use it for every denied workspace.
- Limit resource workspace tabs to the permissions of the role, and hide the
  tab strip when only one tab is available.
- Gate campus administration and building management separately in
  `HierarchyPanel`.
- Use the shared role labels in the shell, session menu, institution landing,
  invitations and membership screens.
- Add the invitations guard for roles without invitation permission.

## Boundaries

- Frontend source and frontend tests only.
- No API, migration or permission changes.
- Frontend role checks remain presentation logic. The backend stays
  authoritative for every request.

## Acceptance criteria

- A role sees only the tabs and controls its API permissions allow.
- Every denied workspace shows the same heading, alert and "Go to my overview"
  link.
- Role labels come from one module.
- Tests, lint and production build pass.

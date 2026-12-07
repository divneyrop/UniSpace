# UNISPACE-FE-005 — Password-reset screens

Ticket ID: UNISPACE-FE-005  
Status: Implemented; frontend regression suite passes (commit `5383c5d`)
Dependency: BE-012 (password-reset API)

## Objective

Let users request a password-reset email and complete the reset through the
existing non-enumerating API.

## Scope

- Add a "Forgot password" entry point to the login experience.
- Submit an email to `POST /api/v1/auth/password-reset/` and always show the
  API's generic success message.
- Parse the existing `#reset?uid=<uid>&token=<token>` link format and submit
  `uid`, `token`, and `new_password` to the confirmation endpoint.
- Preserve invitation acceptance routing (`#invite=...`) without confusing it
  with reset links.
- Clear reset credentials from the URL after completion and never log or
  persist the reset token in application state beyond the active form flow.
- Add focused tests for generic request feedback, hash parsing, validation,
  success, expired/invalid tokens, and invitation-route regression.

## Boundaries

- Frontend source and frontend tests only.
- Do not change authentication, token, or API behavior.
- Do not edit backend code, migrations, API contracts, package manifests, or
  shared backend-owned documentation.

## Acceptance criteria

- Known and unknown email addresses receive identical user-facing request
  feedback.
- Invalid or expired reset links show a clear recoverable error.
- Password and token values are never logged or placed in persistent browser
  storage.
- Tests, lint, and production build pass.

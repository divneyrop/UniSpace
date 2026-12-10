# UniSpace frontend

The React/Vite frontend connects to the Django REST API. By default, API
requests use `http://127.0.0.1:8000/api/v1`. Override this with
`VITE_API_BASE_URL` when the backend runs at a different address.

Run the backend and frontend in separate terminals:

```powershell
cd backend
python manage.py runserver
```

```powershell
cd frontend
npm run dev
```

The initial authentication flow supports email/password sign-in, loading the
user's membership context, role-aware navigation, refresh-token rotation,
and logout. The signed-in session survives a page reload and is cleared on
logout, session expiry or a rejected refresh.

Session storage trade-off: tokens and the active institution id are kept in
`sessionStorage`, not `localStorage` and not only in memory. A reload keeps the
user signed in and the current screen usable, while the session disappears when
the tab closes. The tokens are readable by any script running on this origin,
so the backend still enforces every role, institution and campus rule. Use a
hosting setup with a strict Content Security Policy to reduce script injection
risk, and keep access tokens short-lived. Moving to httpOnly refresh cookies
would remove token access from script entirely; that needs a backend change.

Navigation state lives in the URL hash (`#/resources?campus_id=...`). A refresh
or a shared link restores the active view, filters and the open record. Unknown
views and malformed filters fall back to a safe screen with a short notice.

Run `npm run lint`, `npm test` and `npm run build` to validate the frontend.

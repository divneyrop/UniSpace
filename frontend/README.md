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
authenticated user's membership context, role-aware navigation, refresh-token
rotation, and logout. Tokens are held in memory only; reloading the page
requires signing in again.

Run `npm run lint` and `npm run build` to validate the frontend.

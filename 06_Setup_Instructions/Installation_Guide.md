# Installation Guide — HackFusion (Team QuadZilla)

## Prerequisites

- **Python 3.12+** and **[uv](https://github.com/astral-sh/uv)**
- **Node.js 22+** and **npm**
- **Supabase PostgreSQL** project (Session Pooler on port `5432`)

---

## 1. Environment Setup

Copy the example templates and populate values out-of-band (never commit `.env` files):

```powershell
# Backend
Copy-Item backend\.env.example backend\.env

# Frontend
Copy-Item frontend\.env.example frontend\.env
```

See `Environment_Configuration.md` for every variable name and purpose.

---

## 2. Database Setup (Run Once on Target Database)

> Do **not** run migrations or seeds against a shared/production database without owner approval.

```powershell
cd backend
uv run alembic upgrade head
uv run python -m scripts.seed_departments
uv run python -m scripts.seed_categories
uv run python -m scripts.seed_demo_data
```

---

## 3. Run the Backend Locally (Terminal 1)

```powershell
cd backend
uv sync
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- Health check: `http://127.0.0.1:8000/health`
- OpenAPI docs: `http://127.0.0.1:8000/api/docs`
- OpenAPI JSON: `http://127.0.0.1:8000/api/openapi.json`

*Note:* Ensure your shell does not override `DATABASE_URL` with an unused local PostgreSQL URL.

---

## 4. Run the Frontend Locally (Terminal 2)

```powershell
cd frontend
npm ci
npm run dev
```

- Web app: `http://localhost:3000`
- Demo sign-in: `http://localhost:3000/auth/login` (when `APP_ENV=development` and `DEMO_MODE=true`)

| Role | Demo Email | Dev Token |
|---|---|---|
| Citizen | `citizen@demo.in` | `mock-dev-token` |
| Officer | `officer@demo.in` | `mock-officer-token` |
| Senior Officer | `senior@demo.in` | `mock-senior-token` |
| Admin | `admin@demo.in` | `mock-admin-token` |

Mock phone OTP: `123456`.

---

## 5. Run Verification Suites

```powershell
# Backend (offline isolated InMemoryStore when TEST_DATABASE_URL is unset)
cd backend
uv run ruff check .
uv run pytest tests/ -q

# Frontend
cd frontend
npm run lint
npx tsc --noEmit
npm test
npm run build
```

If running from the submission copy under `01_Source_Code/Backend` and `01_Source_Code/Frontend`, use those paths in place of `backend` and `frontend`.

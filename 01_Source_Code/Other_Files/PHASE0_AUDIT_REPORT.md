# Phase 0 — Repository Audit & Baseline Verification

**Repository:** HackFusion (QuadZilla)
**Branch:** `shrey-phase-0` (independent Phase 1 implementation branch based on `d81f14e`; do not switch branches before committing.)
**Date:** 2026-12-30
**Scope:** Backend (Python/FastAPI) + Frontend (Next.js/TypeScript) + CI + Docs
**Constraint:** Audit and baseline documentation only — no Phase 1 security implementation applied to `backend/app/` or `frontend/src/`.

---

## 1. Baseline Test Results

### Backend (`pytest` + `ruff`)
| Command | Result |
|---|---|
| `pytest tests/ -v` | **23 passed, 0 failed** |
| `ruff check .` | **All checks passed (0 errors)** |

Tests collected across 4 active test files (plus 1 empty placeholder `test_phase0_and_auth.py`):
- `test_api_integration.py` — 11 tests (health, auth/me, intake sessions, confirm, idempotency, list, detail/timeline, work orders, review queue)
- `test_core_schema_migration.py` — 6 tests (tables, FKs, unique constraints, CHECK constraints, indexes, Alembic offline SQL)
- `test_scaffold_smoke.py` — 4 tests (alembic config, package imports, `.env.example` keys/secrets, URL normalization)
- `test_walking_skeleton.py` — 2 tests (graph submission policy decision, sensitive case routing)

**Warning:** 8 `DeprecationWarning` instances in `backend/app/core/idempotency.py:57` — `asyncio.iscoroutinefunction()` is deprecated in Python 3.14 and slated for removal in 3.16 (`inspect.iscoroutinefunction()` should be used).

### Frontend (Vitest + ESLint + TypeScript + Build)
| Command | Result |
|---|---|
| `npx vitest run` | **11 passed, 3 files** |
| `npx eslint .` / `npm run lint` | **Passed (0 errors, 0 warnings)** |
| `npx tsc --noEmit` | **Passed (0 errors)** in current workspace state after `next build` |
| `npm run build` | **Passed** — all 25 App Router routes compiled |

> **Note on `tsc --noEmit` vs stale `.next/` artifacts:** `frontend/tsconfig.json` includes `.next/types/**/*.ts`. When `.next/` contains outdated route types from earlier builds while standalone `npx tsc --noEmit` runs without a fresh `next build`, TypeScript can fail on stale generated files. In the current workspace (after `npm run build`), `npx tsc --noEmit` exits `0`. The frontend owner (Shreyas) should independently verify a clean sequence (`npm ci && npx tsc --noEmit && npm run build` without pre-existing `.next/`).

### CI Workflows
- `.github/workflows/backend-ci.yml` — runs Ruff lint check + Pytest against an isolated `pgvector/pgvector:pg16` PostgreSQL service (`auth.users` bootstrapped, Alembic migrated, categories seeded).
- `.github/workflows/frontend-ci.yml` — runs `npm ci`, ESLint, `npx tsc --noEmit`, Vitest, and `npm run build` on Node 22.

---

## 2. Repository Structure

```
QuadZilla/
├── backend/                 # Python/FastAPI (uv, uv.lock)
│   ├── app/                 # Source: api, core, database, graph, llm, models, repositories, schemas, services, tools, workers, agents, evidence, observability, policy, realtime, recurrence
│   ├── migrations/          # Alembic: 0001_core_schema, 0002_extension_schema
│   ├── scripts/             # Seed, demo, policy, import scripts
│   ├── tests/               # 23 pytest tests (isolated in-memory DB locally; TEST_DATABASE_URL in CI)
│   ├── .env                 # UNTRACKED / gitignored — local runtime credentials (Finding #1)
│   ├── .env.example         # Tracked — empty secret values
│   ├── pyproject.toml       # Project config + ruff + pytest settings
│   └── uv.lock              # Locked dependencies
├── frontend/                # Next.js 15 + TypeScript (npm)
│   ├── src/
│   │   ├── app/             # App Router pages (citizen, officer, admin, auth, onboarding)
│   │   ├── components/      # shadcn/ui + shared
│   │   ├── hooks/           # realtime, index
│   │   ├── lib/             # auth, api-client, i18n, supabase, socket, query-client, offline-queue, utils (+ .test.ts files)
│   │   └── types/
│   ├── tests/e2e/           # Playwright: grievance-confirmation.spec.ts
│   ├── .env                 # UNTRACKED / gitignored — local public Supabase settings (Finding #2)
│   ├── .env.example         # Tracked
│   ├── package.json         # vitest, playwright, eslint, next 15
│   └── vitest.config.ts     # jsdom, @ alias, unit + src test includes
├── docs/                    # decisions.md, test-plan.md, demo-script.md, architecture/, contracts/, api/openapi.json, database/erd.md
├── datasets/                # raw/processed/fixtures
├── README.md                # Setup, demo logins, API endpoints, security notes
├── BLUEPRINT_HACKFUSION.md  # Team blueprint: roles, 7 extensions, 36-hour plan, safety rules
└── .github/workflows/       # backend-ci.yml, frontend-ci.yml
```

**Team division (from blueprint):**
- Akash — Backend platform (DB, auth, API, real-time); Extensions 3 (linked tasks), 5 (server side)
- Shubham — Policy, agents, workflow graph, integration; Extensions 1 (live policy), 7 (escalation)
- Deepesh — AI (intake, voice, retrieval, duplicates, photos, tracing); Extensions 2 (injection), 4 (repair evidence), 6 (recurrence)
- Shreyas — Frontend (citizen/officer panels); Extension 5 (browser side), screens for all extensions

---

## 3. Findings (Implementation-Ready)

### Finding #1 — Credential Hygiene & Incident Response for `backend/.env` (SECURITY CRITICAL)
**File:** `backend/.env` (untracked, ignored by `.gitignore`)
**Severity:** High
**Details:** Real credentials exist in the local untracked `backend/.env` file (`SUPABASE_SERVICE_ROLE_KEY`, `DATABASE_URL` with embedded database password, LLM provider keys, and Langfuse secret key). Git history scans (`git log --all --stat` and `git log --all -S` checks) show no `.env` files were committed to Git history. However, because credential values from `backend/.env` and `frontend/.env` were previously included in an earlier local draft of this report, those credentials must be treated as disclosed. `.env.example` keeps all secret values empty.

**Required remediation (out-of-band by repository owner):**
1. Rotate the Supabase service-role credential.
2. Reset the PostgreSQL database password and update the Session Pooler connection string.
3. Rotate all exposed LLM provider keys (`GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`).
4. Rotate `LANGFUSE_SECRET_KEY`.
5. Update local `.env` files out-of-band without committing them or pasting credentials into reports/chats; consider adding pre-commit secret scanning (`gitleaks` / `detect-secrets`).

### Finding #2 — `frontend/.env` Supabase Public Configuration
**File:** `frontend/.env` (untracked, ignored by `.gitignore`)
**Severity:** Low
**Details:** `frontend/.env` contains `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY`. Previously observed formatting looked corrupted (duplicated key prefix). Although Supabase anon/publishable keys are public client values, verify/regenerate the publishable key in the Supabase dashboard alongside Finding #1 rotation and ensure `frontend/.env` matches `.env.example` key names without malformed values.

### Finding #3 — `docs/decisions.md` Prepared for Phase 1
**File:** `docs/decisions.md`
**Severity:** Resolved (was Medium)
**Details:** Was 0 bytes at baseline audit. Now populated with the repository architecture, safety-rule, auth, and testing decisions before parallel Phase 1 work begins.

### Finding #4 — `docs/test-plan.md` Prepared for Phase 1
**File:** `docs/test-plan.md`
**Severity:** Resolved (was Medium)
**Details:** Was 0 bytes at baseline audit. Now populated with the backend, frontend, security/RBAC, and 7-extension acceptance test plan.

### Finding #5 — `backend/tests/test_phase0_and_auth.py` is empty
**File:** `backend/tests/test_phase0_and_auth.py` (untracked, 0 bytes)
**Severity:** Low (non-blocking)
**Details:** Empty placeholder file. Active tests are maintained in `test_api_integration.py`, `test_core_schema_migration.py`, `test_scaffold_smoke.py`, and `test_walking_skeleton.py`. Populate during Phase 1 auth/RBAC hardening or remove.

### Finding #6 — DeprecationWarning in `idempotency.py`
**File:** `backend/app/core/idempotency.py:57`
**Severity:** Low
**Details:** `asyncio.iscoroutinefunction(run)` is deprecated in Python 3.14 (removal in 3.16), emitting 8 warnings during pytest.

**Recommended action:** Replace with `inspect.iscoroutinefunction()` in Phase 1.

### Finding #7 — TypeScript Check and `.next/types` Coupling
**File:** `frontend/tsconfig.json:25`
**Severity:** Low
**Details:** `tsconfig.json` includes `.next/types/**/*.ts`. If `.next/` contains stale generated files from prior layouts, standalone `npx tsc --noEmit` can fail with `TS6053`; on clean checkouts (CI) or after `npm run build`, `npx tsc --noEmit` passes (`0` errors). Frontend owner should independently verify `npm ci && npx tsc --noEmit && npm run build` cleanly.

### Finding #8 — `backend/test_intake.py` is a manual script, not a test
**File:** `backend/test_intake.py` (untracked)
**Severity:** Low
**Details:** Standalone async script at backend root; not collected by pytest.

---

## 4. Security Posture (Line-Verified Audit — Phase 1 Gaps Identified)

### Confirmed Controls
- `.env` files are gitignored (`backend/.env` and `frontend/.env` are untracked and absent from Git history); `.env.example` files hold empty secret placeholders.
- Dev auth tokens (`DEV_TOKENS` in `backend/app/api/deps.py:29-55`) are active only when `settings.app_env == "development" and settings.demo_mode`.
- `require_role(allowed_roles)` is defined in `backend/app/api/deps.py:312-324` and applied to 5 admin endpoints in `backend/app/api/v1/admin.py` (`/users`, `/audit-logs`, `/system-health`, `GET/POST /demo/clock`).
- No `REJECTED` value exists in `GRIEVANCE_STATUSES` / DB `CHECK` constraint (`app/models/grievance.py`).
- Supabase service-role key is backend-only (`backend/.env`), not referenced in `frontend/src/`.

### Verified Authorization Gaps (Must Fix in Phase 1)

Code inspection shows **`require_role()` is NOT yet applied across operational grievance, review, policy, or real-time endpoints.** Current dependency/check inventory:

| Operation / Endpoint | Code Location | Current Auth Dependency | Verified Gap |
|---|---|---|---|
| **Grievance status updates** (`PATCH /api/v1/grievances/{grievance_id}/status`) | `app/api/v1/grievances.py:191-209`, `app/services/grievance.py:237-253` | `Depends(get_current_profile)` | No `require_role(["officer", "admin"])`, no department ownership check, no `authorize()` / transition guard; any authenticated citizen can update status. |
| **Grievance timeline access** (`GET /api/v1/grievances/{grievance_id}/timeline`) | `app/api/v1/grievances.py:151-188` | `Depends(get_current_profile)` | No citizen ownership check (`grievance.citizen_id`), no department scoping, no sensitive/identity-hiding guard; any authenticated user with UUID can read timeline. |
| **Grievance assignment** (`POST /api/v1/grievances/{grievance_id}/assign`) | `app/api/v1/grievances.py:212-235` | `Depends(get_current_profile)` | No `require_role(["officer", "admin"])`, no department authorization; any authenticated user can reassign grievances. |
| **Review decisions** (`POST /api/v1/reviews/{review_id}/decision`) | `app/api/v1/reviews.py:57-90`, `app/services/review.py:50-87` | `Depends(get_current_profile)` | No `require_role(["officer", "admin"])`, no senior-officer / `can_review_sensitive` validation; any authenticated user can approve/modify a review. |
| **Policy activation** (`POST /api/v1/policy/activate`) | `app/api/v1/policy.py:70-94`, `app/policy/activation.py:61-81`, `app/policy/authorize.py:10-24` | `Depends(get_current_profile)` | No `require_role(["admin"])` on route; `app/policy/authorize.py:authorize()` is currently a no-op stub returning unconditionally. |
| **Sensitive grievance access** (`GET /api/v1/grievances/{grievance_id}`, `GET /api/v1/grievances`) | `app/api/v1/grievances.py:66-149` | `Depends(get_current_profile)` | `list_grievances` scopes citizens by `citizen.id` and officers with `department_id` to their department (officers with `department_id=None` fall through to unscoped list). `get_grievance` checks `if profile.role == "citizen" and citizen and grievance.citizen_id != citizen.id`, which skips denial if `citizen is None`, lacks officer department scoping, and does not enforce `can_review_sensitive` or `identity_hiding` PII masking. |
| **Real-time room joining** (Socket.IO `join_room`) | `app/main.py:42-50`, `app/realtime/rooms.py:6-8`, `app/realtime/auth.py:15-50` | Token verified in `connect` via `authenticate_socket` (`{profile_id, role}`) | `rooms.join_room()` unconditionally returns `True` without checking room prefix/ownership/role/sensitivity, and `main.py` ignores the boolean return value and never calls `await sio.enter_room(sid, room)`. |

Also note: `GET /api/v1/admin/dashboard` (`app/api/v1/admin.py:20-28`) uses `Depends(get_current_profile)` rather than `require_role(["admin"])`.

---

## 5. Test Coverage Gaps

| Area | Covered | Gap |
|---|---|---|
| Backend API (intake, grievances, auth) | Yes (11 integration tests) | Needs Phase 1 RBAC/403 denial tests for all 7 sensitive endpoints + room joins |
| Backend schema/migrations | Yes (6 tests) | No extension-schema (`0002`) migration assertions yet |
| Graph runner | Yes (2 walking skeleton tests) | No node-level agent / policy unit tests |
| Frontend lib utilities | Yes (11 Vitest tests) | No React component tests |
| Frontend E2E | Playwright spec exists (`grievance-confirmation.spec.ts`) | Requires live backend + frontend; not run in Phase 0 audit |
| Docs | `docs/decisions.md` & `docs/test-plan.md` now prepared | `docs/demo-script.md` remains empty (0 bytes) |

---

## 6. Phase 0 Conclusion

**Build & baseline tests are passing** (23 backend pytest tests, backend Ruff, 11 frontend Vitest tests, ESLint, `tsc --noEmit`, and Next.js build of 25 routes), **but Phase 1 cannot ship without immediate credential rotation (Finding #1) and strict RBAC/ownership/room authorization fixes (Section 4 table).**

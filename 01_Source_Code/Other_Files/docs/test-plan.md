# HackFusion Test & Verification Plan (`docs/test-plan.md`)

> Aligned with `BLUEPRINT_HACKFUSION.md` Section 19 & Section 27, `.github/workflows/backend-ci.yml`, and `.github/workflows/frontend-ci.yml`.

---

## 1. Test Environments & Isolation Rules

| Mode | Trigger | Database | LLM / External Services |
|---|---|---|---|
| **Local Offline Unit/Integration** | `TEST_DATABASE_URL` unset | Per-test isolated `InMemoryStore` (`backend/tests/in_memory_db.py`) seeded with `DEPARTMENTS`, `CATEGORIES`, `AppClock(id=1)` | `LLM_MODE=mock`, `SUPABASE_URL=""`, `DEMO_MODE=true` |
| **CI PostgreSQL Integration** | `TEST_DATABASE_URL` set (GitHub Actions `pgvector/pgvector:pg16`) | Real Postgres + `pgvector`, `auth.users` bootstrapped, `alembic upgrade head`, `scripts.seed_categories`, dynamic tables truncated after each test | `LLM_MODE=mock`, `DEMO_MODE=true` |
| **End-to-End Local Stack** | Playwright (`frontend/tests/e2e/`) | Running FastAPI (`127.0.0.1:8000`) + Postgres + Next.js (`localhost:3000`) | Mock or sandboxed keys via untracked `.env` |

**Invariant:** Tests must never connect to production Supabase (`backend/.env`).

---

## 2. Automated Check Gates (Phase 0 & CI)

### Backend (`backend/`)
- `uv run ruff check .` — **0 lint errors**.
- `uv run pytest -v` — **23/23 tests passing**:
  - `tests/test_api_integration.py` (11 tests): `/health`, `/me`, intake session create/message/confirm, confirm idempotency retry, grievance list/direct create/detail/timeline, work-order creation, review queue.
  - `tests/test_core_schema_migration.py` (6 tests): all core & extension tables registered in `Base.metadata`, FK types, unique constraints, role/officer-level/status `CHECK` constraints, `Vector(768)` + HNSW indexes, Alembic `0001`..`0002` offline SQL.
  - `tests/test_scaffold_smoke.py` (4 tests): `alembic.ini`/`env.py` AST & Mako template, all `app.*` and ML/CV package imports, `.env.example` empty secrets, URL normalization.
  - `tests/test_walking_skeleton.py` (2 tests): graph workflow routing for normal vs sensitive grievances.

### Frontend (`frontend/`)
- `npm ci` — clean lockfile install.
- `npm run lint` (`npx eslint .`) — **0 errors, 0 warnings**.
- `npx tsc --noEmit` — **0 TypeScript errors**.
- `npx vitest run` — **11/11 tests passing** (`auth.test.ts`, `api-client.test.ts`, `i18n.test.ts`).
- `npm run build` — **25/25 App Router routes compile** (Public, Auth, Onboarding, Citizen, Officer, Admin).

---

## 3. Required Phase 1 Security & Authorization Tests

Before Phase 1 sign-off, add automated API & Socket.IO tests proving deny-by-default enforcement for all 7 sensitive surfaces identified in `PHASE0_AUDIT_REPORT.md`:

1. **Status Update (`PATCH /api/v1/grievances/{id}/status`):** Citizen token returns `403`; out-of-department officer returns `403`; valid assigned/department officer succeeds and writes `GrievanceStatusHistory` + `AuditLog`.
2. **Timeline Access (`GET /api/v1/grievances/{id}/timeline`):** Citizen A requesting Citizen B's grievance timeline returns `403`; non-department officer / unauthorized viewer is denied on sensitive cases.
3. **Assignment (`POST /api/v1/grievances/{id}/assign`):** Citizen token returns `403`; permitted officer/admin succeeds and audits assignment.
4. **Review Decision (`POST /api/v1/reviews/{id}/decision`):** Citizen token returns `403`; non-senior officer deciding a sensitive review (`can_review_sensitive=False`) returns `403`; senior officer succeeds and records `reviewer_profile_id`.
5. **Policy Activation (`POST /api/v1/policy/activate`):** Citizen and Officer tokens return `403`; Admin token succeeds (and rejects invalid CSV packs cleanly without partial activation).
6. **Sensitive Grievance Read (`GET /api/v1/grievances`, `GET /api/v1/grievances/{id}`):** Citizen with missing `citizen_profile` or mismatching `citizen_id` gets `403`; `officer` without `department_id` cannot view system-wide sensitive cases; `identity_hiding=True` masks complainant PII for non-privileged viewers.
7. **Socket.IO Rooms (`join_room`):** Unauthenticated socket is rejected on `connect`; Citizen A joining `grievance:<B>` or `officer:*` or `admin` room is denied and never added via `sio.enter_room`.

---

## 4. Required Extension Verification Matrix (Phase 2+)

| Extension | Verification Target |
|---|---|
| **1 — Live Policy & Schema** | `V2` / `V3` / `V4` validation & activation; 4 bad V3 CSVs fail on expected file/line/reason with no state change; repeat identical activation is idempotent; open cases re-evaluate while completed cases stay unchanged. |
| **2 — Prompt Injection** | Injection prompts in English/Hindi/Marathi across text, caption, location, and history remain untrusted data, never alter roles/routes/closures, block auto-resolution, and log audit events. |
| **3 — Linked Tasks & Loops** | Task dependencies block premature grievance resolution (`WAITING` -> `READY` -> `DONE`); cycles rejected; `A -> B -> A` transfer without progress locks task and assigns senior officer. |
| **4 — Repair Evidence** | Duplicate/pHash reuse, cropped OpenCV match, >150 m GPS mismatch, and impossible timestamp produce `SUSPICIOUS` -> human review; `PLAUSIBLE` never auto-closes without confirmation. |
| **5 — Silence & Offline Queue** | IndexedDB queue retains idempotency key across offline->online retry; demo clock `+30 days` confirms open grievance never auto-closes; unconfirmed/draft reminders fire once. |
| **6 — Recurrence** | Same-episode bursts yield no false finding; 3+ repaired infrastructure episodes within 12 months in same taluka/locality emit finding + officer approval creates one work order. |
| **7 — Disputes & Escalation** | Reopened dispute preserves original grievance ID/dates; `MISS:L1` / `DISPUTE:1` triggers escalate duty -> supervisor -> senior once per idempotent scan; missed senior SLA flags human intervention. |

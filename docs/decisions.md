# Architecture & Implementation Decisions (`docs/decisions.md`)

> Authority rule: The official HackFusion problem statement and `HackFusion_Policy_Updates` pack take precedence over `BLUEPRINT_HACKFUSION.md`. Any deviation or resolved ambiguity is logged here.

---

## DEC-001 — Modular Monolith Architecture
- **Decision:** Run one Next.js 15 App Router frontend (`frontend/`), one FastAPI + Socket.IO ASGI backend (`backend/`), one PostgreSQL + `pgvector` database (`Supabase` in deployment, `pgvector/pgvector:pg16` in CI), and one LangGraph workflow (`app/graph/`).
- **Rationale:** Matches 36-hour hackathon delivery constraints while keeping strict module boundaries (`api -> services -> repositories -> models`, `graph -> agents`).

## DEC-002 — Separation of AI Proposals, Policy Decisions, and Tool Execution
- **Decision:** LLMs propose intake extractions, summaries, and classifications (`ai_summary`, category candidates, sentiment, similarity); deterministic Python code (`app/policy/`, `app/agents/rule_based/`, `app/services/`) decides routes, SLAs, sensitivity, and permissions; authorised backend services execute DB mutations and audit logs.
- **Safety invariants:**
  1. No `REJECTED` status exists in `GRIEVANCE_STATUSES` or database `CHECK` constraints (`app/models/grievance.py`).
  2. Sensitive grievances (`category.sensitive`, keyword signals, or flagged cases) never auto-close or bypass human review.
  3. Model outputs can never downgrade sensitivity or self-grant permissions.
  4. Duplicate suggestions preserve every individual grievance record (`incidents` linking only, never delete/merge).

## DEC-003 — Authentication, Dev Tokens, and Role Model
- **Decision:** Supabase Auth JWT (`RS256`/`ES256` verified against `SUPABASE_JWKS_URL`) is authoritative in production. Fixed `DEV_TOKENS` (`app/api/deps.py`) are enabled **only** when `APP_ENV=development` and `DEMO_MODE=true`.
- **Roles & Officer Levels:** Product roles are `citizen`, `officer`, and `admin` (`profiles.role`). Officer hierarchy (`duty`, `supervisor`, `senior`) and `can_review_sensitive` live on `officer_profiles`, not as extra top-level roles. Public sign-in always creates `citizen`.

## DEC-004 — Required Shared Primitives Across Extensions
- **Demo Clock (`app/core/clock.py`, `app_clock`):** All SLA deadlines, reminders, and escalation scans read `async_now()` / `clock.now()`; auth tokens and rate limits always use real UTC wall-clock time.
- **Idempotency (`app/core/idempotency.py`, `idempotency_keys`):** Intake confirmation (`intake:confirm`), grievance creation (`grievance:create`), work orders (`work_order:create`), escalations, and policy activation use idempotency keys so retries return the stored result without duplicating side effects. Confirmed intake retries verify `intake.citizen_id == citizen_id`, `intake.status == "CONFIRMED"`, and `intake.grievance_id` match before returning cached results.
- **Unified Permission Boundary (`app/api/deps.py` + `app/policy/authorize.py`):** Every privileged/state-changing route must enforce both route-level role checks (`require_role(...)`) and entity/policy authorization (`authorize(...)`) before Phase 1 completion.

## DEC-005 — Offline & CI Test Database Strategy
- **Decision:** Tests must never read production credentials from local `.env`.
  - When `TEST_DATABASE_URL` is set (GitHub Actions `pgvector/pgvector:pg16` service), integration tests execute against PostgreSQL with Alembic migrations (`0001_core_schema`, `0002_extension_schema`), bootstrapped `auth.users` rows, and seeded `departments`/`grievance_categories`, truncating transactional tables per test.
  - When `TEST_DATABASE_URL` is unset (offline local runs), `backend/tests/conftest.py` activates `InMemorySessionFactory` (`backend/tests/in_memory_db.py`) because ORM models use PostgreSQL-specific `UUID`, `JSONB`, `Vector(768)`, and `auth.users` schema features incompatible with SQLite.

## DEC-006 — Repository Tracking & Secret Hygiene
- **Decision:** `.gitignore` ignores `.env` / `.env.*` (except `*.env.example`) and anchors Python packaging `/lib/` + `/lib64/` with `!/frontend/src/lib/` so frontend shared modules remain tracked in Git and available to CI. Real credentials must never appear in committed files or audit reports.

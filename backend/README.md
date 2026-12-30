# HackFusion Backend

Agentic AI-Powered Grievance Redressal Ecosystem — Python + FastAPI backend.

## Structure

```
backend/
├── app/
│   ├── __init__.py
│   ├── main.py                 # FastAPI app entry point (Akash)
│   ├── api/
│   │   ├── deps.py             # Auth, DB, settings dependencies (Akash)
│   │   └── v1/                 # All route modules (Akash + slice owners)
│   ├── config/
│   │   └── settings.py         # Pydantic settings from .env (Akash)
│   ├── core/
│   │   ├── clock.py            # Demo-aware clock (Akash)
│   │   └── idempotency.py      # Idempotency key helper (Akash)
│   ├── database/
│   │   └── session.py          # Async SQLAlchemy engine/session (Akash)
│   ├── graph/                  # LangGraph workflow (Shubham)
│   │   ├── state.py            # GrievanceGraphState TypedDict
│   │   ├── workflow.py         # Graph builder
│   │   ├── nodes.py            # Node implementations
│   │   ├── runner.py           # run_grievance_workflow, run_intake_turn, resume_human_review
│   │   └── checkpointer.py     # PostgreSQL checkpointer
│   ├── llm/                    # LLM gateway & providers (Deepesh)
│   │   ├── gateway.py          # LLMGateway with mock mode, budget, retry
│   │   ├── embeddings.py       # Gemini embedding-2 adapter
│   │   ├── speech_to_text.py   # Groq Whisper adapter
│   │   ├── providers/          # base, mock, groq, openrouter
│   │   ├── prompts/            # Clarification templates (en/hi/mr)
│   │   └── __init__.py
│   ├── agents/                 # Agent implementations
│   │   ├── rule_based/         # Shubham (prescreen, policy, duplicate, sla_priority, action, escalation)
│   │   └── llm_based/          # Deepesh (intake, retrieval, summary)
│   ├── policy/                 # Shubham (Extension 1: live policy)
│   │   ├── activation.py       # Parse, validate, activate policy updates
│   │   ├── validator.py        # Safety validation
│   │   ├── parser.py           # CSV parsing
│   │   ├── rules.py            # Local rule engine
│   │   └── authorize.py        # authorize(actor, action, grievance)
│   ├── services/               # Domain services (Akash)
│   │   ├── auth.py             # Google OAuth profile, phone claiming
│   │   ├── grievance.py        # Create, list, status update
│   │   ├── notification.py     # Create notifications
│   │   ├── audit.py            # Append-only audit log
│   │   ├── tasks.py            # Extension 3: linked tasks
│   │   ├── reminders.py        # Extension 5: reminders
│   │   ├── status.py           # Status transition validation
│   │   └── assignment.py       # Create assignments
│   ├── repositories/           # Data access layer (Akash)
│   │   ├── user.py, grievance.py, audit.py, evidence.py, escalation.py,
│   │   ├── incident.py, notification.py, policy.py, recurrence.py,
│   │   ├── review.py, task.py, intake.py
│   ├── models/                 # SQLAlchemy ORM models (Akash)
│   │   ├── __init__.py         # All model exports on Base.metadata
│   │   ├── grievance.py        # Grievance, Category, Embedding, Assignment, etc.
│   │   ├── user.py             # Profile, CitizenProfile, OfficerProfile, Department
│   │   ├── audit.py            # AuditLog, AppClock, IdempotencyKey, LlmCache, LlmUsage
│   │   ├── incident.py, intake.py, notification.py, review.py,
│   │   ├── recurrence.py, task.py, escalation.py, evidence.py, policy.py
│   ├── tools/                  # Action tool registry (Shubham)
│   │   ├── registry.py, assignment.py, notification.py, escalation.py
│   ├── observability/          # Deepesh (Langfuse, tracing, PII masking)
│   │   ├── langfuse_client.py
│   │   ├── tracing.py
│   │   └── pii_masking.py
│   ├── evidence/               # Deepesh (Extension 4: repair evidence)
│   │   ├── fingerprint.py, crop.py, location.py, verdict.py
│   ├── recurrence/             # Deepesh (Extension 6: recurring problems)
│   │   ├── episodes.py, findings.py
│   ├── realtime/               # Akash (Socket.IO server)
│   │   ├── server.py, auth.py, rooms.py, events.py
│   └── workers/                # Akash (background jobs)
│       ├── workflow_worker.py, sla_scheduler.py
├── migrations/
│   ├── versions/
│   │   ├── 0001_core_schema.py      # Core tables (29 tables)
│   │   └── 0002_extension_schema.py # Extension tables (Ext 1,3,4,5,6,7)
│   ├── env.py
│   └── script.py.mako
├── scripts/
│   ├── seed_categories.py       # Departments + Category Master seed
│   ├── seed_demo_data.py        # Demo citizen, officers, sample grievance
│   ├── seed_departments.py
│   ├── seed_embeddings.py
│   ├── import_history.py
│   ├── demo_reset.py
│   ├── demo_extensions.py       # Scripted fallback for each extension demo
│   ├── policy_check.py          # Independent policy checker (Deepesh)
│   └── policy_check.py
├── tests/
│   ├── test_scaffold_smoke.py   # Package imports, env vars
│   ├── test_core_schema_migration.py # SQLAlchemy models + Alembic
│   └── test_walking_skeleton.py # Graph runner end-to-end
├── pyproject.toml               # Dependencies (Akash owns)
├── uv.lock
├── .env.example                 # Environment variables (no secrets)
├── alembic.ini
└── README.md
```

## Team Ownership

| Member | Area | Extensions Led |
|--------|------|----------------|
| **Akash** | Backend platform: database, auth, API, real-time, workers | 3 (linked tasks), 5 (server side) |
| **Shubham** | Policy, agents, workflow graph, integration | 1 (live policy), 7 (escalation) |
| **Deepesh** | AI: intake, voice, retrieval, duplicates, photos, tracing | 2 (injection), 4 (repair evidence), 6 (recurrence) |
| **Shreyas** | Frontend: citizen and officer panels | 5 (browser side), all extension screens |

## Setup

1. Copy `.env.example` to `.env` and fill in required values.
2. Install dependencies: `pip install -e .`
3. Set `DATABASE_URL` to a Supabase PostgreSQL connection string.
4. Run migrations: `alembic upgrade head`
5. Seed data: `python -m scripts.seed_categories && python -m scripts.seed_demo_data`
6. Start server: `uvicorn app.main:app --reload`

## Environment Variables

See `backend/.env.example` for the full list. Secrets are never committed.

## Testing

```bash
cd backend
pip install pytest pytest-asyncio
pytest tests/ -v
```

## Walking Skeleton (Phase 1, H3–H9)

Goal: citizen signs in, submits grievance, gets tracking number + policy decision.

- `POST /api/v1/grievances` — submit with idempotency key, runs LangGraph workflow
- `GET /api/v1/grievances` — list citizen's grievances (cursor pagination)
- `GET /api/v1/grievances/{id}` — get detail
- `GET /api/v1/grievances/{id}/timeline` — status timeline
- `PATCH /api/v1/grievances/{id}/status` — update status (officer/admin)
- `POST /api/v1/grievances/{id}/assign` — assign department/officer
- `GET /api/v1/auth/me` — current profile
- `POST /api/v1/auth/phone/verify` — phone OTP verification

Mock mode is default (`LLM_MODE=mock`) — no real AI provider calls needed for development.

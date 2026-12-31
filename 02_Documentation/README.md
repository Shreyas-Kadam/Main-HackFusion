# HackFusion 4.0 — Team QuadZilla

**Agentic AI-Powered Grievance Redressal Ecosystem**

HackFusion transforms a traditional submit-and-wait grievance portal into an accountable, AI-assisted redressal platform with citizen, officer, and admin panels. It supports English (`en`), Hindi (`hi`), and Marathi (`mr`), conversational & voice-assisted intake, deterministic policy enforcement, `pgvector` RAG case memory, duplicate/incident clustering, proactive SLA escalation, human-in-the-loop review, and append-only audit logging.

> **Core Principle:** The LLM proposes, deterministic code decides, and authorized backend tools execute.

---

## Core Features

1. **Multilingual Conversational & Voice Intake** — Draft → clarify → confirm gate before ticket submission (`POST /api/v1/intake/sessions`, `POST /api/v1/intake/transcribe` with 25 MB & MIME checks).
2. **Safety & Policy Gatekeeper** — Official Category Master enforces `sensitive`, `identity_hiding`, `allow_auto_resolve`, and `sla_days`. No `REJECTED` status exists in the application or database `CHECK` constraint. Sensitive grievances can never be auto-closed or downgraded.
3. **9-Node LangGraph Workflow** — `prescreen → intake → policy → retrieval → duplicate → sla_priority → policy_gate → [action | human_review]`.
4. **Vector RAG & Duplicate Clustering** — 768-dimension `pgvector` HNSW indexes for semantic precedent retrieval and multi-factor incident grouping (preserving every citizen's unique tracking number).
5. **Proactive SLA & Recurrence Monitoring** — Breach-risk calculation, scheduler jobs (`0003_phase6_scheduler_jobs`), escalation ladder (`duty → supervisor → senior`, capped at level 3), and recurring-issue detection.
6. **Hardened Backend Tools & Audit Logs** — Real DB persistence + append-only `AI_SYSTEM` / `USER` audit entries, server-side actor & recipient authorization, TOCTOU row-locking on escalation, idempotent retries, and normalized denial messages preventing grievance-existence probing.
7. **Repair Evidence Verification** — pHash fingerprint distance, OpenCV crop detection, GPS proximity (>150 m), and timestamp order checks (`PLAUSIBLE`, `NEEDS_MORE_EVIDENCE`, `SUSPICIOUS`).
8. **Offline Support & Real-Time Updates** — IndexedDB offline queue with stable idempotency keys and Socket.IO authorized room updates.

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS v4, shadcn/ui, TanStack Query, React Hook Form + Zod, Recharts, Socket.IO Client, IndexedDB (`idb`) |
| **Backend** | Python 3.12+, FastAPI, SQLAlchemy (async), Pydantic v2, PostgreSQL / Supabase (Session Pooler), `pgvector`, Alembic, LangGraph, `python-socketio`, OpenCV, Pillow, `imagehash` |
| **AI / Observability** | Groq (`openai/gpt-oss-120b`, `whisper-large-v3-turbo`), Google Gemini (`gemini-embedding-2`, 768-dim), OpenRouter (optional), Langfuse v5 (with PII masking) |
| **Testing & CI** | `pytest`, `pytest-asyncio`, `ruff`, `vitest`, `eslint`, `playwright`, GitHub Actions |

---

## Submission Structure (`QuadZilla/`)

- `01_Source_Code/Frontend/` — Next.js 15 application source (clean copy; no `node_modules` or `.env`).
- `01_Source_Code/Backend/` — FastAPI + LangGraph backend source (clean copy; no `.venv` or `.env`).
- `01_Source_Code/Database/` — Alembic migrations (`0001`–`0003`), `alembic.ini`, and seed scripts.
- `01_Source_Code/Other_Files/` — CI workflows (`.github/`), architecture/audit docs, and project guides.
- `02_Documentation/` — `README.md`, `Project_Overview.pdf`, `Architecture_Diagram.png`.
- `03_Demo/` — `Demo_Script.md` and `Screenshots/`.
- `04_Test_Cases/` — `Test_Cases.pdf` and `Sample_Test_Data/`.
- `05_Presentation/` — Presentation slot (`Project_Presentation.pptx`).
- `06_Setup_Instructions/` — `Installation_Guide.md`, `Requirements.txt`, `Environment_Configuration.md`.

---

## Local Verification Status

| Check | Result |
|---|---|
| Backend `ruff check .` | Passed (0 errors) |
| Backend `pytest tests/ -q` (offline `InMemoryStore`) | **162 passed** |
| Frontend `eslint` | Passed (0 errors) |
| Frontend `tsc --noEmit` | Passed (0 errors) |
| Frontend `vitest run` | **30 passed** (6 files) |
| Frontend `next build` | Passed (**28 routes** compiled) |

---

## Known Limitations / External Credentials Required

- **Langfuse live trace export:** SDK v5 observation/event/flush lifecycle and PII masking are wired and unit-tested, but live export returned `403 Forbidden` during offline verification; requires valid Langfuse credentials/host verified out-of-band.
- **Live LLM / STT:** Defaults to `LLM_MODE=mock`; live Groq/Gemini extraction and transcription require valid API keys.
- **Live PostgreSQL concurrency:** Offline pytest runs against `InMemoryStore` (`TEST_DATABASE_URL` unset); `FOR UPDATE` locking and savepoint rollback should be verified against a dedicated test PostgreSQL instance.
- **Not implemented:** Outbound email/WhatsApp delivery, external HTTP webhook relay (mock callback endpoint exists), and GIS hotspot map.
- **Hindi/Marathi translations:** Implemented in UI; recommend native-speaker QA prior to live judging.
- **Presentation & screenshots:** Add final `Project_Presentation.pptx` to `05_Presentation/` and UI captures to `03_Demo/Screenshots/`.

---

## Team QuadZilla

- **Akash** — Backend platform (DB, auth, API, realtime), Extensions 3 & 5 (server)
- **Shubham** — Policy engine, workflow graph, integration, Extensions 1 & 7
- **Deepesh** — AI intake, voice, retrieval, duplicates, evidence, tracing, Extensions 2, 4 & 6
- **Shreyas** — Frontend (citizen/officer/admin panels), Extension 5 (browser)

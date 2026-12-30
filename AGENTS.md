# AGENTS.md — HackFusion Development Rules

## 1. Project Identity

You are the coding agent working on **HackFusion**, an AI-assisted grievance redressal platform.

Repository: `D:\QuadZilla`

Before making changes, read:

1. `AGENTS.md`
2. `PROJECT.md`
3. `BLUEPRINT_HACKFUSION.md`
4. `README.md`
5. `docs/decisions.md`
6. `docs/test-plan.md`
7. `PHASE0_AUDIT_REPORT.md`

These documents establish project rules, architecture, implementation phases and verification expectations.

If instructions conflict, follow this priority:

1. Official hackathon/problem-statement requirements, if present in the repository.
2. `BLUEPRINT_HACKFUSION.md` and its non-negotiable safety rules.
3. `docs/decisions.md` for recorded decisions.
4. `PROJECT.md` for the current phase and roadmap.
5. `AGENTS.md` for coding workflow.
6. Existing implementation, where it does not violate the above.

Never silently resolve a major architectural or contract conflict. Explain it and ask before proceeding.

---

## 2. Current Working Scope

The current implementation focus is **backend security, workflow correctness, integration and testing**.

The frontend is being handled by another team member.

### Frontend boundary

- Do not modify files under `frontend/`.
- Do not reformat, rename, delete or regenerate frontend files.
- Do not change frontend dependencies or configuration.
- Do not modify frontend API contracts without first documenting the backend requirement and coordinating with the frontend owner.
- You may inspect frontend code and API calls to understand integration requirements.
- Report frontend integration issues without independently fixing frontend implementation.

### Backend scope

Work primarily inside:

- `backend/app/`
- `backend/tests/`
- `backend/migrations/` only when explicitly required and approved
- `backend/scripts/` only when a phase requires it
- `docs/`
- `.github/workflows/` only when explicitly required by the active phase

Do not take over another teammate's assigned module without documenting the coordination need.

---

## 3. Mandatory Safety Rules

These rules are non-negotiable.

### 3.1 AI must never make final human decisions

- AI may classify, summarize, recommend, prioritize and detect patterns.
- AI must not reject a citizen grievance.
- AI must not make final review, appeal or dispute decisions.
- Human officers remain responsible for consequential decisions.
- AI-generated recommendations must be distinguishable from human-approved outcomes.

### 3.2 Sensitive grievance protection

- Sensitivity must be a one-way ratchet: once a grievance is marked sensitive, ordinary workflow operations must not silently downgrade it.
- Sensitive grievances must not leak through list, detail, timeline, search, retrieval, realtime or analytics endpoints.
- Apply the required senior-officer/reviewer permissions.
- Do not expose protected citizen identity or evidence to unauthorized users.
- Never treat a missing citizen/profile/department association as permission to access data.

### 3.3 Authorization

- Authentication alone does not mean authorization.
- Enforce role, ownership, department scope and sensitivity permissions at the backend.
- Never trust role, profile ID, department ID or ownership supplied by the client without verifying it against the authenticated server-side profile.
- Deny by default.
- Use explicit authorization dependencies and service-level checks where appropriate.
- Return consistent HTTP errors without leaking sensitive information.

### 3.4 Secrets and environment

- Never read secrets into reports, logs, prompts, test output or documentation.
- Never print `.env` contents.
- Never commit `.env` files or credentials.
- Never request that the user paste replacement credentials into chat.
- Do not modify `.env` or `.env.example` unless the task explicitly requires a safe, non-secret template change.
- Do not rotate credentials. Credential rotation is an owner-controlled, out-of-band operation.
- Use environment variable names in documentation, never actual values.

### 3.5 Database protection

- Do not run migrations against a real or shared database without explicit approval.
- Do not run database reset, drop, truncate, destructive seed or cleanup commands against a shared database.
- Do not assume a database URL points to a disposable test database.
- The project uses the Supabase **Session Pooler**. Do not replace it with a direct connection as a workaround.
- Preserve the existing SQLAlchemy async database architecture.
- Before running database-dependent tests, inspect the test configuration and verify isolation.
- Prefer isolated test fixtures and transaction rollback.
- If the database target is unclear, stop and ask.

---

## 4. Engineering Rules

### 4.1 Inspect before editing

Before changing a module:

1. Read the complete relevant file.
2. Read its callers and dependencies.
3. Read related schemas, models, repositories and tests.
4. Check the current Git status and branch.
5. Identify existing contracts and compatibility requirements.
6. Explain the root cause before implementing a non-trivial fix.

Do not rewrite a working module simply because a different architecture is preferred.

### 4.2 Minimal, focused changes

- Implement only the active phase.
- Avoid unrelated refactoring.
- Preserve existing API routes and response formats unless a documented change is approved.
- Preserve database compatibility.
- Avoid duplicate services, repositories, models or workflow implementations.
- Reuse existing project abstractions.
- Do not introduce unnecessary dependencies.
- Do not create placeholder implementations that falsely report success.

### 4.3 API and schema compatibility

- Inspect `contracts/`, OpenAPI specifications and existing Pydantic schemas before changing an API.
- Keep request and response schemas consistent with implementation.
- Maintain existing `/api/v1` conventions.
- Preserve error response conventions.
- Do not silently rename fields or change enum values.
- Update relevant tests and documentation when an approved contract changes.

### 4.4 Code quality

Backend:

- Follow existing Python conventions.
- Use type hints.
- Use Pydantic validation where appropriate.
- Use asynchronous operations consistently with the existing FastAPI/SQLAlchemy architecture.
- Use structured logging without secrets or unnecessary personal information.
- Keep business rules out of route handlers where service-layer abstractions already exist.
- Run Ruff and pytest after relevant changes.

Frontend:

- Do not implement frontend changes under this assignment.

### 4.5 Tests are mandatory

Every behavior change must have tests.

For authorization changes, test at least:

- Unauthenticated request.
- Authenticated citizen with no ownership.
- Citizen attempting officer/admin action.
- Officer from another department.
- Officer without a required department.
- Unauthorized sensitive-case access.
- Authorized user access.
- Missing or invalid profile association.

Use existing fixtures and test conventions.

Do not weaken, skip or delete tests merely to obtain a passing result.

---

## 5. Phase-Based Execution

Follow the phase sequence in `PROJECT.md`.

- Work on only one active phase at a time.
- Do not silently start a later phase.
- Before implementation, provide a short phase plan with affected files and tests.
- After implementation, run the relevant verification commands.
- Report incomplete work honestly.
- Do not claim a phase is complete merely because the code compiles.

### Phase completion requirements

A phase is complete only when:

1. Its requirements are implemented.
2. Relevant automated tests pass.
3. Security and regression cases are covered.
4. Existing contracts remain compatible or approved changes are documented.
5. Documentation is updated where needed.
6. No unrelated files were modified.
7. Remaining limitations are explicitly listed.

---

## 6. Git Workflow

- Never switch branches automatically.
- Never create a branch automatically.
- Never merge, rebase, reset, cherry-pick, commit or push without explicit user approval.
- Never discard uncommitted user changes.
- Never run `git clean`.
- Never overwrite another teammate's work.
- Inspect `git status -sb` before and after each implementation task.
- Preserve existing commits and the current pull-request workflow.
- Do not stage files automatically.

If the current branch is unexpected, report it and ask before changing branches.

---

## 7. Required Working Method

For every phase, follow this sequence:

### A. Understand

- Read the phase requirements.
- Inspect existing implementation.
- Identify dependencies and ownership.
- Find existing tests.

### B. Plan

Present:

- Root cause or missing behavior.
- Files expected to change.
- Files explicitly excluded.
- Implementation steps.
- Test cases.
- Risks and assumptions.

### C. Implement

- Make the smallest complete implementation.
- Add or update tests.
- Keep changes within the active phase.
- Stop if a database, API contract or ownership decision requires approval.

### D. Verify

Run relevant checks, normally:

```powershell
cd backend
uv run ruff check .
uv run pytest tests/ -v
```

Run targeted tests first when appropriate. Do not claim a command passed unless it actually ran successfully.

### E. Report

Provide:

1. What changed.
2. Why it changed.
3. Files modified.
4. Tests added or updated.
5. Exact commands and results.
6. Security implications.
7. Known limitations.
8. Whether the phase is complete or blocked.

---

## 8. Communication Rules

- Explain technical decisions in clear, direct language.
- Do not hide failures.
- Do not invent test results.
- Do not assume an API, service or integration works just because a stub exists.
- Clearly distinguish implemented, partially implemented, mocked and unimplemented behavior.
- Ask one focused question when a decision blocks safe implementation.
- Do not make broad changes based on assumptions.

**Primary objective:** Build a secure, reliable, testable HackFusion backend while preserving the team's architecture, ownership boundaries, existing work and citizen-safety requirements.
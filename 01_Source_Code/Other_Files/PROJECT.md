# PROJECT.md — HackFusion Roadmap and Implementation Context

## 1. Project Overview

**HackFusion** is an AI-assisted grievance redressal platform designed to help citizens submit grievances, help government officers process them, and support accountable resolution through structured workflows.

The system should support:

- Citizen grievance submission.
- Multilingual and voice-assisted intake.
- Grievance validation and classification.
- Sensitive grievance detection and protected routing.
- AI-assisted retrieval and duplicate detection.
- Priority and SLA-risk prediction.
- Officer assignment and action tracking.
- Human review and decision-making.
- Policy-driven workflow decisions.
- Evidence collection and verification.
- Escalation, reminders and recurrence detection.
- Auditability and observability.

The system follows:

**Intake → Validate → Retrieve → Analyze → Act → Track**

AI assists the workflow. It must not replace human authority.

---

## 2. Technology Stack

### Backend

- Python
- FastAPI
- Pydantic
- SQLAlchemy
- PostgreSQL / Supabase
- Alembic
- LangGraph
- Existing AI/LLM integrations
- Existing observability and tracing integrations

### Frontend

- Next.js 15
- React 19
- TypeScript
- Tailwind CSS
- Existing frontend API and Supabase integrations

**Ownership note:** Frontend implementation is currently handled by another teammate. The active coding assignment described here is backend-focused. Frontend may be inspected for API compatibility but must not be modified.

### Tooling

- `uv` for backend dependency and command management.
- `pytest` for backend testing.
- `ruff` for Python linting.
- `npm` for frontend dependencies and scripts.
- GitHub Actions for CI.

Preserve existing dependencies and project configuration unless a phase requires an approved change.

---

## 3. Architecture and Existing Components

Inspect the actual repository before relying on this inventory. Existing modules may be complete, partial, mocked or stubs.

Relevant backend areas include:

- `backend/app/api/` — API routes and dependencies.
- `backend/app/core/` — configuration, authentication and shared infrastructure.
- `backend/app/database/` — database session and metadata.
- `backend/app/models/` — database models.
- `backend/app/schemas/` — request and response schemas.
- `backend/app/repositories/` — data access.
- `backend/app/services/` — business logic.
- `backend/app/graph/` — workflow graph.
- `backend/app/agents/` — AI and agent components.
- `backend/app/policy/` — policy processing and activation.
- `backend/app/evidence/` — evidence workflows.
- `backend/app/observability/` — audit and tracing.
- `backend/app/realtime/` — realtime communication.
- `backend/app/recurrence/` — recurring grievance detection.
- `backend/migrations/` — database migrations.
- `backend/tests/` — backend test suites.

API convention: `/api/v1`.

Inspect actual route registration and OpenAPI output before assuming a route is available.

---

## 4. Phase 0 — Repository Audit and Baseline

**Status: Completed as an audit and documentation phase.**

Phase 0 established the baseline, reviewed architecture, examined security and identified implementation gaps.

### Verified baseline

- Backend Ruff checks passed.
- Backend pytest baseline: 23 tests passed.
- Frontend Vitest baseline: 11 tests passed.
- Frontend ESLint passed.
- Frontend TypeScript and build were subsequently re-verified successfully during remediation.
- `docs/decisions.md` and `docs/test-plan.md` were populated.
- Audit documentation was scrubbed of exposed credential strings.
- Git history secret scan reported no matching exposed secrets.

### Remaining owner action

Credential rotation is an out-of-band owner responsibility. The coding agent must not rotate credentials or access provider dashboards.

### Important audit findings

The audit identified insufficient authorization coverage across:

- Grievance status updates.
- Grievance timeline access.
- Officer assignment.
- Review decisions.
- Policy activation.
- Sensitive grievance list and detail access.
- Realtime room joining.

The presence of authentication or `require_role()` in a module does not establish that all endpoints are correctly authorized.

**Phase 0 is the baseline. Do not repeat its audit or rewrite its documentation unless a new discrepancy is found.**

---

## 5. Phase 1 — Backend Security and Access Control

**Priority: Critical**

### Objective

Ensure that authenticated users can only perform actions and access records permitted by their role, ownership, department and sensitivity level.

### Main work

1. Review and harden authentication and authorization dependencies.
2. Enforce citizen ownership checks for grievance access.
3. Enforce officer department scope.
4. Restrict grievance status changes to authorized roles.
5. Restrict officer assignment to authorized roles and departments.
6. Restrict review decisions to eligible reviewers.
7. Protect policy activation with administrator authorization.
8. Correct sensitive grievance access and identity visibility.
9. Validate realtime room membership and authorization.
10. Replace the deprecated coroutine check in `backend/app/core/idempotency.py` with the supported `inspect` equivalent, if still applicable.

### Security-specific requirements

- Deny by default.
- A citizen must not update grievance status, assign officers, decide reviews or activate policies.
- A citizen must not read another citizen's grievance or timeline.
- An officer must not access grievances outside their authorized department scope.
- An officer with no department must not receive unscoped access.
- Missing citizen/profile relationships must not bypass ownership checks.
- Sensitive grievances must require the appropriate permission.
- Realtime room joins must verify that the authenticated user is authorized for the requested room.
- Verify the actual room-join implementation, including whether the Socket.IO room is entered after authorization.

### Tests

Add explicit positive and negative authorization tests for every sensitive endpoint.

### Completion gate

No identified sensitive endpoint may rely solely on authentication when role, ownership, department or sensitivity checks are required.

---

## 6. Phase 2 — Sensitive Grievance Workflow and Intake Safety

**Priority: Critical**

### Objective

Ensure sensitive grievances are identified and protected throughout the complete intake and workflow lifecycle.

### Main work

1. Review the complete intake sequence.
2. Perform required sensitive-content screening before sending citizen text to an external LLM.
3. Preserve the sensitive flag through persistence and workflow transitions.
4. Ensure sensitive grievances are routed to the correct review process.
5. Create required human-review records.
6. Ensure ordinary grievance lists and retrieval do not expose protected cases.
7. Verify identity-hiding and evidence-access rules.
8. Ensure workflow retries and updates cannot downgrade sensitivity.

### Tests

- Sensitive content is screened before model invocation.
- Sensitive flag persists after submission.
- Sensitive flag cannot be downgraded through normal updates.
- Sensitive cases create the required review record.
- Unauthorized users cannot access sensitive details.
- Authorized senior reviewers can access the appropriate information.
- Sensitive data is not leaked through timeline, search, retrieval or realtime events.

### Completion gate

Sensitive grievance protection must work from initial submission through review and tracking.

---

## 7. Phase 3 — Agent and LangGraph Workflow Completion

**Priority: High**

### Objective

Complete the core grievance workflow and replace false-success stubs with real, testable behavior.

### Main work

1. Inspect the current LangGraph graph and node implementations.
2. Verify the Intake → Validate → Retrieve → Analyze → Act → Track flow.
3. Verify state transitions and persistence.
4. Ensure validation results are saved for officer confirmation.
5. Ensure priority and SLA predictions are correctly calculated and persisted.
6. Connect human-review record creation to the appropriate workflow path.
7. Implement real officer assignment/action behavior where currently stubbed.
8. Ensure tool outputs and graph actions are auditable.
9. Implement safe retries and idempotency.
10. Verify failure paths and partial workflow recovery.

### Tests

- Node-level unit tests.
- Graph transition tests.
- Persistence tests.
- Failure and retry tests.
- Human review creation tests.
- Officer action tests.
- Sensitive-case routing tests.

### Completion gate

The workflow must perform real persisted actions and must not report successful completion for unimplemented operations.

---

## 8. Phase 4 — Policy Engine and Prompt-Injection Protection

**Priority: High**

### Objective

Implement trustworthy policy updates and protect agent tools from untrusted instructions.

### Extension 1 — Live Policy Changes

Current audit concern: policy activation may report success without saving a policy version, and parsed policy inputs may be empty.

Work:

- Inspect policy file formats and existing parser implementations.
- Parse actual policy inputs.
- Validate policy contents and required fields.
- Create versioned policy records.
- Activate a policy atomically.
- Preserve the previous active version if validation or activation fails.
- Record the actor, version and activation event.
- Restrict activation to authorized administrators.
- Ensure workflow decisions use the intended active policy version.

### Extension 2 — Prompt-Injection Protection

Work:

- Identify all untrusted inputs, including grievance text, uploaded content, retrieved documents and policy data.
- Detect suspicious instructions and untrusted prompt content.
- Keep citizen text and retrieved content separate from trusted system instructions.
- Enforce tool permissions independently of model output.
- Remove any permissive authorization stub that allows every action.
- Require explicit server-side permission checks before sensitive tools execute.
- Log security events without exposing protected content.

### Tests

- Invalid policy input is rejected.
- Failed activation does not replace the previous active policy.
- Valid activation creates a new version.
- Unauthorized activation is denied.
- Prompt-injection content cannot authorize privileged actions.
- Tool permissions are checked independently of LLM output.

### Completion gate

Policy activation must be persistent, versioned, atomic and authorized. Prompt-injection defenses must be backed by enforceable tool permissions.

---

## 9. Phase 5 — Seven Extensions

**Priority: High**

Implement and test the seven blueprint extensions without duplicating existing modules.

### Extension 1 — Live Policy Changes

Covered in Phase 4. Validate the final integrated behavior here.

### Extension 2 — Prompt-Injection Protection

Covered in Phase 4. Validate all relevant agent/tool paths here.

### Extension 3 — Linked Tasks and Hand-Off Loops

- Inspect existing task and transfer endpoints.
- Verify task ownership and department permissions.
- Implement safe officer hand-offs.
- Prevent infinite transfer loops.
- Maintain task and transfer history.
- Ensure task completion is auditable.

### Extension 4 — Repair Evidence

- Verify uploaded evidence files rather than trusting a URL or link string.
- Validate file ownership and access.
- Verify evidence metadata and allowed file types.
- Connect evidence to the correct grievance and repair workflow.
- Preserve human review of evidence verdicts.
- Protect sensitive evidence.

### Extension 5 — Silent Citizens and Poor Connectivity

Backend/server-side responsibilities:

- Support saved drafts and offline submissions.
- Track citizen response state.
- Persist reminder records.
- Provide reliable retry/idempotency behavior.
- Ensure reminder generation does not duplicate messages.
- Expose the correct state to the frontend owner.

The frontend owner handles browser-side offline behavior and user interface.

### Extension 6 — Recurring Problems

- Verify recurrence detection against historical grievance data.
- Use meaningful matching criteria.
- Preserve explainable links between recurring cases.
- Prevent duplicate recurrence records.
- Ensure recurrence recommendations do not make final human decisions.

### Extension 7 — Disputes and Missed Deadlines

- Verify dispute submission and escalation behavior.
- Track deadlines and missed deadlines.
- Enforce authorized human review.
- Maintain escalation history.
- Prevent AI from deciding disputes or rejecting grievances.
- Integrate escalation with the scheduler in Phase 6.

### Completion gate

Each extension must have working backend behavior, authorization, persistence and automated tests. A placeholder endpoint or mocked success response does not count as completion.

---

## 10. Phase 6 — Scheduler and Background Automation

**Priority: High**

### Objective

Make reminders, SLA monitoring and escalations run automatically and reliably.

### Main work

1. Inspect existing worker and scheduler architecture.
2. Identify the existing SLA and reminder services.
3. Implement scheduled SLA scans.
4. Generate reminders for eligible silent citizens.
5. Trigger missed-deadline escalation.
6. Ensure idempotent job execution.
7. Prevent duplicate reminders and escalation events.
8. Add safe retry and failure logging.
9. Record job execution and relevant audit events.
10. Ensure scheduler behavior is configurable.

### Tests

- Eligible records are processed.
- Ineligible records are skipped.
- Repeated job execution does not duplicate effects.
- Missed deadlines trigger the correct escalation.
- Job failure does not corrupt grievance state.
- Time-based behavior is tested with controlled clocks.

### Completion gate

The scheduler must execute real backend operations and be safe to retry.

---

## 11. Phase 7 — Missing Backend Modules and Integrations

**Priority: Medium to High**

### Objective

Complete backend modules identified as missing or placeholder implementations.

Inspect actual implementation before deciding whether each module needs new code.

Areas identified for review:

- Notifications.
- Incidents.
- Officer management.
- Backend speech-to-text integration.
- Audit and observability.
- Langfuse tracing.

### Main work

- Replace placeholder endpoints with real services where required.
- Persist and retrieve relevant records.
- Enforce authorization.
- Validate request and response schemas.
- Integrate with existing workflow services.
- Ensure errors are handled safely.
- Add unit and integration tests.

### Speech-to-text

- Connect the supported transcription provider to the actual upload flow.
- Validate file type and size.
- Handle provider errors and timeouts.
- Preserve the original audio and transcription metadata according to project requirements.
- Do not fabricate a transcript or return an empty successful transcript when transcription has not occurred.

### Observability

- Verify real trace creation and correlation.
- Keep secrets and sensitive grievance content out of trace metadata.
- Provide useful trace identifiers and error context.
- Do not claim tracing is working based only on an initialized SDK.

### Completion gate

Every implemented module must perform its advertised operation, persist required state and enforce permissions.

---

## 12. Phase 8 — End-to-End Testing and Integration

**Priority: Critical before final submission**

### Objective

Verify the complete citizen-to-officer-to-citizen workflow.

### Main journey

1. Citizen authenticates.
2. Citizen submits a grievance.
3. Intake validation and screening execute.
4. Grievance is persisted.
5. Citizen receives a confirmation/reference.
6. Officer sees the authorized grievance in the queue.
7. Officer reviews and performs an authorized action.
8. Human review occurs where required.
9. SLA and status updates are tracked.
10. Citizen sees the permitted status and timeline updates.

### Additional journeys

- Sensitive grievance submission and protected routing.
- Duplicate grievance detection.
- Evidence upload and verification.
- Linked task and officer hand-off.
- Silent citizen reminder.
- Recurring grievance detection.
- Dispute and missed-deadline escalation.
- Policy activation and policy-version usage.

### Testing rules

- Use isolated test data.
- Do not run destructive tests against a shared database.
- Verify authorization failures as well as successful flows.
- Test realtime room authorization.
- Verify API compatibility with the frontend teammate.
- Record actual test results and unresolved defects.

### Completion gate

The main citizen → officer → citizen journey must pass against the integrated application, with security and failure paths covered.

---

## 13. Phase 9 — Submission Readiness

**Priority: Final**

### Objective

Prepare a reliable, demonstrable and explainable submission.

### Main work

- Verify Google sign-in using owner-managed credentials.
- Verify the real Langfuse trace workflow and prepare a safe public trace if permitted.
- Verify real speech-to-text.
- Coordinate complete Hindi and Marathi translations with a fluent speaker.
- Verify demo data and demo accounts.
- Prepare and rehearse the four required demo scenarios from the official blueprint.
- Verify startup instructions.
- Verify backend and frontend environment variable documentation.
- Verify CI results.
- Prepare architecture and security explanations.
- Document known limitations honestly.

Do not expose secrets, real citizen information or sensitive grievance evidence in the demo.

### Completion gate

The demo must be reproducible, the main workflow must work, and all claims must be supported by actual implementation and test evidence.

---

## 14. Team Ownership and Coordination

Preserve the blueprint's ownership model unless the team explicitly agrees to a change.

- **Akash:** Backend platform — database, authentication, APIs and realtime; Extension 3 and server-side Extension 5.
- **Shubham:** Policy, agents, workflow graph and integration; Extension 1 and Extension 7.
- **Deepesh:** AI intake, voice, retrieval, duplicates, evidence/photo processing and tracing; Extension 2, Extension 4 and Extension 6.
- **Shreyas:** Frontend citizen/officer panels and browser-side Extension 5.

The frontend is currently handled by another teammate. Do not modify it as part of this backend implementation assignment.

When a task crosses ownership boundaries:

1. Identify the dependency.
2. Document the required contract or behavior.
3. Coordinate with the owner.
4. Avoid implementing a competing version of their module.

---

## 15. Global Definition of Done

A phase or feature is not complete until:

- The actual behavior exists.
- Authorization is enforced.
- Data is persisted correctly.
- Failure paths are handled.
- Automated tests cover success and denial cases.
- Existing API contracts remain compatible or approved changes are recorded.
- No secrets or protected data are exposed.
- Relevant documentation is updated.
- Verification commands have actually passed.
- Remaining limitations are listed.

Never mark a stub as complete.

---

## 16. Current Starting Point

- Phase 0 audit and remediation documentation are complete.
- Phase 1 is the next active implementation phase.
- The first priority is backend authorization and sensitive-data access control.
- Frontend implementation is out of scope.
- Credential rotation is an owner-controlled manual action.
- Preserve the current Git branch and uncommitted work.
- Do not commit, push, merge, rebase or switch branches without explicit approval.

**Current active phase: Phase 1 — Backend Security and Access Control.**
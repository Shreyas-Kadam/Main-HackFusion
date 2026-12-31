# Database Artifacts

Contains copies of the HackFusion database migration and seed assets (authoritative originals remain in `backend/migrations/` and `backend/scripts/`):

- `alembic.ini` — Alembic configuration.
- `migrations/versions/0001_core_schema.py` — Core schema (`profiles`, `citizen_profiles`, `officer_profiles`, `departments`, `grievance_categories`, `grievances`, `grievance_embeddings`, `historical_grievances`, `historical_embeddings`, `assignments`, `work_orders`, `grievance_status_history`, `sla_escalations`, `human_reviews`, `audit_logs`, `app_clock`, etc.).
- `migrations/versions/0002_extension_schema.py` — Extension tables (`grievance_tasks`, `task_dependencies`, `task_transfers`, `repair_evidence`, `recurrence_findings`, `reminders`, `policy_versions`, `grievance_deadlines`, `escalation_triggers`).
- `migrations/versions/0003_phase6_scheduler_jobs.py` — Scheduler job run tracking (`scheduled_job_runs`).
- `scripts/` — `seed_departments.py`, `seed_categories.py`, `seed_demo_data.py`, `seed_embeddings.py`, `demo_reset.py`.

**Important:** The project uses Supabase PostgreSQL via the **Session Pooler** (port `5432`) with `pgvector` (`Vector(768)` + HNSW cosine indexes).

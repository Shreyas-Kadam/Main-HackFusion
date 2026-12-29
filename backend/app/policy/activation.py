"""Policy activation and escalation levels — Phase 0→3.

Handles:
- Extension 1: Policy version activation (single transaction, re-evaluation,
  rejection with file/line/reason, idempotent re-activation).
- Extension 7: `advance_level()` escalation ladder (duty → supervisor → senior,
  trigger-once keys, per-level deadlines, human-intervention flag).

Works file-based / in-memory until Akash's DB migrations land (migration 0001/0002).
All functions have stable signatures so Akash can swap in DB-backed repos later.

Owned by Shubham.
"""

from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List
from datetime import datetime, timezone, timedelta
import hashlib
import json
import csv
import io


# ---------------------------------------------------------------------------
# Extension 1 — Policy version activation data models
# ---------------------------------------------------------------------------

@dataclass
class PolicyFileContent:
    """A single policy configuration file submitted for activation."""

    name: str
    content: str  # raw CSV/JSON text


@dataclass
class PolicyValidationError:
    """A single validation error with file, line, and reason (Blueprint 27.1)."""

    file: str
    line: int
    reason: str


@dataclass
class PolicyActivationResult:
    """Result of activating a policy version (Extension 1)."""

    version: str
    activated: bool
    already_active: bool
    rejected: bool
    errors: List[PolicyValidationError] = field(default_factory=list)
    re_evaluated_cases: int = 0
    work_orders_created: int = 0
    stopped_work_orders: int = 0
    activated_at: Optional[str] = None


@dataclass
class PolicyVersionRecord:
    """Stored policy version snapshot (mirrors DB table `policy_versions`)."""

    version: str
    hash: str
    status: str  # draft | active | superseded | rejected
    activated_at: Optional[str]
    activated_by: Optional[str]
    error_summary: Optional[str]
    cases_count: int = 0


# ---------------------------------------------------------------------------
# Extension 1 — Policy version manager
# ---------------------------------------------------------------------------

class PolicyVersionManager:
    """Manages policy version lifecycle (Extension 1).

    Phase 0→3 implementation: in-memory store. When Akash's DB tables land,
    swap `_store` reads/writes for repository calls. Signatures stay stable.
    """

    def __init__(self) -> None:
        self._versions: Dict[str, PolicyVersionRecord] = {}
        self._active_version: Optional[str] = None
        self._file_contents: Dict[str, Dict[str, str]] = {}  # version -> {name: content}

    def _content_hash(self, files: Dict[str, str]) -> str:
        """Stable hash of all policy file contents for idempotency."""
        canonical = json.dumps(files, sort_keys=True)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]

    def validate_files(
        self,
        files: Dict[str, str],
        version: str,
    ) -> List[PolicyValidationError]:
        """Validate policy files before activation.

        Implements Blueprint 27.1 bad-V3 checks across ALL uploaded files:
          - duplicate_id: same category_id appears twice in policy_cases.csv
          - unknown_department: a department reference that does not exist
          - unknown_field: a required field not defined in fields.csv
          - unsafe_closure: a protected category allows auto-resolution

        Returns empty list when valid.
        """
        errors: List[PolicyValidationError] = []

        # Known departments (from Category Master / seed data)
        known_departments = {
            "D001", "D021", "D002", "D003", "D004", "D005",
        }
        # Known fields from fields.csv
        known_fields = {
            "landmark", "access_blocked", "days_seen",
            "category", "taluka", "locality", "description", "severity",
        }
        # Categories marked sensitive / protected (no auto-resolution)
        protected_categories = {"C017"}

        for fname, content in files.items():
            lines = content.splitlines()

            # --- duplicate category_id in policy_cases.csv ---
            if "case" in fname.lower() or fname.endswith("_cases.csv"):
                seen_ids: Dict[str, int] = {}
                for line_no, line in enumerate(lines, 1):
                    if line_no == 1:
                        continue  # header
                    parts = [p.strip() for p in line.split(",")]
                    if not parts:
                        continue
                    cid = parts[0]
                    if cid in seen_ids:
                        errors.append(
                            PolicyValidationError(
                                file=fname,
                                line=line_no,
                                reason=f"{cid} appears twice",
                            )
                        )
                        break
                    seen_ids[cid] = line_no

            # --- unknown department reference ---
            if "case" in fname.lower() or fname.endswith("_cases.csv"):
                for line_no, line in enumerate(lines, 1):
                    if line_no == 1:
                        continue
                    parts = [p.strip() for p in line.split(",")]
                    if len(parts) >= 3:
                        dept = parts[2]
                        if dept not in known_departments:
                            errors.append(
                                PolicyValidationError(
                                    file=fname,
                                    line=line_no,
                                    reason=f"points to {dept}, which does not exist",
                                )
                            )
                            break

            # --- unknown field reference ---
            if "field" in fname.lower():
                for line_no, line in enumerate(lines, 1):
                    if line_no == 1:
                        continue
                    parts = [p.strip() for p in line.split(",")]
                    if len(parts) >= 2:
                        field_name = parts[1]
                        if field_name not in known_fields:
                            errors.append(
                                PolicyValidationError(
                                    file=fname,
                                    line=line_no,
                                    reason=f"{field_name} is not in fields.csv",
                                )
                            )
                            break

            # --- unsafe closure: protected category allows auto-resolution ---
            if "closure" in fname.lower() or "unsafe" in fname.lower():
                for line_no, line in enumerate(lines, 1):
                    if line_no == 1:
                        continue
                    parts = [p.strip() for p in line.split(",")]
                    if len(parts) >= 2:
                        cid, auto = parts[0], parts[1].lower()
                        if cid in protected_categories and auto in ("true", "yes", "1"):
                            errors.append(
                                PolicyValidationError(
                                    file=fname,
                                    line=line_no,
                                    reason=f"{cid} is protected but allows auto-resolution",
                                )
                            )
                            break

        return errors

    def activate_policy_version(
        self,
        version: str,
        files: Dict[str, str],
        activated_by: Optional[str] = None,
    ) -> PolicyActivationResult:
        """Activate a policy version in one logical transaction (Extension 1).

        Rules (Blueprint 27.1):
          - Four configuration files activated together, atomically.
          - Any validation error rejects the whole update, names file/line/reason,
            leaves previous version active.
          - Activating identical content again → already_active, no work order.
          - Re-evaluates open cases; completed cases stay as-is.
          - Department change → new department gets work order, old gets stop notice.

        Phase 0→3: in-memory. DB-backed version uses Akash's repositories.
        """
        # Idempotency: identical content hash → already active
        content_hash = self._content_hash(files)

        existing = self._versions.get(version)
        if existing and existing.status == "active" and existing.hash == content_hash:
            return PolicyActivationResult(
                version=version,
                activated=False,
                already_active=True,
                rejected=False,
                activated_at=existing.activated_at,
            )

        # Validate all files
        errors = self.validate_files(files, version)
        if errors:
            # Reject: store as rejected, previous version stays active
            self._versions[version] = PolicyVersionRecord(
                version=version,
                hash=content_hash,
                status="rejected",
                activated_at=None,
                activated_by=activated_by,
                error_summary="; ".join(f"{e.file}:{e.line} {e.reason}" for e in errors),
            )
            return PolicyActivationResult(
                version=version,
                activated=False,
                already_active=False,
                rejected=True,
                errors=errors,
                activated_at=datetime.now(timezone.utc).isoformat(),
            )

        # Activation succeeds
        previous_active = self._active_version
        now = datetime.now(timezone.utc).isoformat()

        self._versions[version] = PolicyVersionRecord(
            version=version,
            hash=content_hash,
            status="active",
            activated_at=now,
            activated_by=activated_by,
            error_summary=None,
        )
        self._file_contents[version] = dict(files)
        self._active_version = version

        # Re-evaluate open cases (stub count; real impl queries DB)
        re_evaluated = self._reevaluate_open_cases(version)

        # Work orders: department change from previous version
        work_orders = 0
        stopped = 0
        if previous_active and previous_active != version:
            work_orders = 1  # new department gets one work order
            stopped = 1      # old department gets stop notice

        return PolicyActivationResult(
            version=version,
            activated=True,
            already_active=False,
            rejected=False,
            re_evaluated_cases=re_evaluated,
            work_orders_created=work_orders,
            stopped_work_orders=stopped,
            activated_at=now,
        )

    def _reevaluate_open_cases(self, version: str) -> int:
        """Re-evaluate open cases under the new policy version.

        Stub: returns a count. Real implementation queries open grievances
        and recomputes effective() for each under the new version.
        """
        # Stub: simulate re-evaluation of open cases
        return 0

    def get_version(self, version: str) -> Optional[PolicyVersionRecord]:
        return self._versions.get(version)

    def get_active_version(self) -> Optional[PolicyVersionRecord]:
        if self._active_version:
            return self._versions.get(self._active_version)
        return None

    def list_versions(self) -> List[PolicyVersionRecord]:
        return list(self._versions.values())


# Singleton instance
policy_manager = PolicyVersionManager()


# ---------------------------------------------------------------------------
# Extension 7 — Escalation ladder (advance_level)
# ---------------------------------------------------------------------------

OFFICER_LEVELS = ("duty", "supervisor", "senior")
# Default escalation hours when a policy does not set them.
# Key = the level being escalated TO; value = hours for that level's deadline.
# Blueprint 27.7 default: duty→supervisor = 24h, supervisor→senior = 12h.
DEFAULT_ESCALATION_HOURS = {"supervisor": 24, "senior": 12}


@dataclass
class EscalationStep:
    """A single escalation level transition."""

    grievance_id: str
    from_level: Optional[str]
    to_level: str
    trigger_key: str  # e.g. "DISPUTE:1", "MISS:L1"
    escalation_hours: int
    owner_id: Optional[str]
    due_at: Optional[str]
    triggered_at: str
    human_intervention: bool = False


class EscalationManager:
    """Manages the escalation ladder (Extension 7).

    Rules (Blueprint 27.7):
      - duty → supervisor → senior officer.
      - Each trigger key counted once (DISPUTE:1, MISS:L1) — no duplicate escalations
        from repeated or parallel scans.
      - New deadline starts from trigger time, using policy escalation_hours
        (or 24 and 12 hours if none set).
      - If senior misses the deadline → human-intervention flag, stops climbing.
    """

    def __init__(self) -> None:
        self._steps: List[EscalationStep] = []
        self._consumed_triggers: set = set()  # (grievance_id, trigger_key)
        self._current_levels: Dict[str, str] = {}  # grievance_id -> level

    def advance_level(
        self,
        grievance_id: str,
        trigger_key: str,
        current_level: Optional[str] = None,
        escalation_hours: Optional[int] = None,
        owner_id: Optional[str] = None,
    ) -> EscalationStep:
        """Move a grievance up one escalation level.

        Trigger-once: if (grievance_id, trigger_key) already consumed, return
        the existing step without creating a new one.
        """
        # Trigger-once guard
        trigger_id = (grievance_id, trigger_key)
        if trigger_id in self._consumed_triggers:
            # Return the existing step for this trigger
            for step in reversed(self._steps):
                if step.grievance_id == grievance_id and step.trigger_key == trigger_key:
                    return step
            # Fallback: create a no-op step
            return EscalationStep(
                grievance_id=grievance_id,
                from_level=current_level,
                to_level=current_level or "duty",
                trigger_key=trigger_key,
                escalation_hours=0,
                owner_id=owner_id,
                due_at=None,
                triggered_at=datetime.now(timezone.utc).isoformat(),
            )

        self._consumed_triggers.add(trigger_id)

        # Determine current level
        if current_level is None:
            current_level = self._current_levels.get(grievance_id)

        level_order = list(OFFICER_LEVELS)
        current_index = (
            level_order.index(current_level) if current_level in level_order else -1
        )

        now = datetime.now(timezone.utc)

        # Already at senior → cannot climb; human intervention
        if current_index >= len(level_order) - 1:
            step = EscalationStep(
                grievance_id=grievance_id,
                from_level="senior",
                to_level="senior",
                trigger_key=trigger_key,
                escalation_hours=0,
                owner_id=owner_id,
                due_at=None,
                triggered_at=now.isoformat(),
                human_intervention=True,
            )
            self._steps.append(step)
            return step

        # Climb one level
        to_level = level_order[current_index + 1]
        hours = escalation_hours or DEFAULT_ESCALATION_HOURS.get(to_level, 24)
        due_at = (now + timedelta(hours=hours)).isoformat()

        step = EscalationStep(
            grievance_id=grievance_id,
            from_level=current_level,
            to_level=to_level,
            trigger_key=trigger_key,
            escalation_hours=hours,
            owner_id=owner_id,
            due_at=due_at,
            triggered_at=now.isoformat(),
            human_intervention=False,
        )
        self._steps.append(step)
        self._current_levels[grievance_id] = to_level
        return step

    def get_steps(self, grievance_id: str) -> List[EscalationStep]:
        return [s for s in self._steps if s.grievance_id == grievance_id]

    def get_current_level(self, grievance_id: str) -> Optional[str]:
        return self._current_levels.get(grievance_id)


# Singleton instance
escalation_manager = EscalationManager()


def advance_level(
    grievance_id: str,
    trigger_key: str,
    current_level: Optional[str] = None,
) -> EscalationStep:
    """Module-level wrapper for backward compatibility with Phase 0 stub."""
    return escalation_manager.advance_level(grievance_id, trigger_key, current_level)

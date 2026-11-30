from datetime import datetime, timezone
import json
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, status

from ..schemas.patients import (
    CorrectionOption,
    IdentityResolutionRequest,
    IdentityResolutionResponse,
    IdentityVerificationRequest,
    IdentityVerificationResponse,
    PatientSummary,
)

DEFAULT_HOUSEHOLDS_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "households.json"

ALL_CORRECTION_OPTIONS: list[CorrectionOption] = [
    "confirm_and_proceed",
    "search_assigned_list",
    "defer_visit",
]

RELIABLE_IDENTIFIERS = ("patient_name", "age", "household_id", "ward_or_guardian")


def _normalise(text: str) -> str:
    return " ".join(text.lower().split())


def _ward_or_guardian_matches(provided: str, guardian_or_landmark: str, ward: str) -> bool:
    """Match a whole guardian name, landmark or ward, never a fragment.

    "Anitha Kumari / Near Anganwadi 3" accepts "Anitha Kumari", "Near Anganwadi 3" or
    the full string; "Ward 3, Rural North" accepts "Ward 3", "Rural North" or the full
    string. A substring check would let a single letter count as a matching identifier.
    """
    provided = _normalise(provided)
    if not provided:
        return False
    candidates = {_normalise(guardian_or_landmark), _normalise(ward)}
    candidates.update(_normalise(part) for part in guardian_or_landmark.split("/"))
    candidates.update(_normalise(part) for part in ward.split(","))
    candidates.discard("")
    return provided in candidates


def _cap6_error(
    status_code: int,
    error: str,
    detail: str,
    fix: str,
    recovery: str,
) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={
            "error": error,
            "detail": detail,
            "fix": fix,
            "recovery": recovery,
        },
    )


class PatientIdentityService:
    """Persona-scoped patient lookup, >=2 identifier gate, and 3-option correction handler."""

    def __init__(self, households_path: Path | None = None) -> None:
        self._path = households_path or DEFAULT_HOUSEHOLDS_PATH
        self._records: list[PatientSummary] = self._load_records()
        self._deferred_visits: list[dict] = []

    def _load_records(self) -> list[PatientSummary]:
        raw = json.loads(self._path.read_text(encoding="utf-8"))
        return [PatientSummary(**item) for item in raw.get("households", [])]

    def list_assigned(self, persona_id: str, query: str | None = None) -> list[PatientSummary]:
        assigned = [r for r in self._records if r.assigned_to == persona_id]
        if not query or not query.strip():
            return assigned
        q = query.strip().lower()
        return [
            r
            for r in assigned
            if q in r.patient_name.lower()
            or q in r.patient_ref.lower()
            or q in r.id.lower()
            or q in r.guardian_or_landmark.lower()
            or q in r.ward.lower()
        ]

    def _get_scoped_patient(self, persona_id: str, patient_ref: str) -> PatientSummary:
        target = next((r for r in self._records if r.patient_ref == patient_ref), None)
        if target is None:
            raise _cap6_error(
                status_code=status.HTTP_404_NOT_FOUND,
                error="patient_not_found",
                detail=f"Patient '{patient_ref}' was not found.",
                fix="Select a patient from your assigned day plan.",
                recovery="search_assigned_list",
            )
        if target.assigned_to != persona_id:
            raise _cap6_error(
                status_code=status.HTTP_403_FORBIDDEN,
                error="cross_persona_access_denied",
                detail=f"Patient '{patient_ref}' is not assigned to persona '{persona_id}'.",
                fix="Query only patients within your own assigned caseload.",
                recovery="use_assigned_persona_caseload",
            )
        return target

    def verify_identity(self, req: IdentityVerificationRequest) -> IdentityVerificationResponse:
        target = self._get_scoped_patient(req.persona_id, req.patient_ref)
        assigned = self.list_assigned(req.persona_id)

        matched: list[str] = []
        mismatched: list[str] = []

        expected_map: dict[str, str] = {
            "patient_name": target.patient_name.strip().lower(),
            "age": str(target.age),
            "household_id": target.id.strip().lower(),
            "ward_or_guardian": target.guardian_or_landmark.strip().lower(),
        }

        for key, raw_val in req.provided_identifiers.items():
            if key not in RELIABLE_IDENTIFIERS:
                continue
            provided_norm = str(raw_val).strip().lower()
            if key == "ward_or_guardian":
                ok = _ward_or_guardian_matches(
                    provided_norm, target.guardian_or_landmark, target.ward
                )
            else:
                ok = provided_norm == expected_map[key]

            if ok:
                matched.append(key)
            else:
                mismatched.append(key)

        duplicate_name_count = sum(
            1
            for r in assigned
            if r.patient_name.strip().lower() == target.patient_name.strip().lower()
        )
        ambiguous_name_match = (
            duplicate_name_count > 1 and "patient_name" in matched and len(matched) < 2
        )

        if mismatched or len(matched) < 2 or ambiguous_name_match:
            reasons: list[str] = []
            if mismatched:
                reasons.append(f"mismatched identifiers: {', '.join(mismatched)}")
            if ambiguous_name_match:
                reasons.append("multiple assigned patients share this name")
            elif len(matched) < 2:
                reasons.append(f"only {len(matched)} identifier(s) matched (need >=2)")

            return IdentityVerificationResponse(
                verified=False,
                blocked=True,
                matched_identifiers=matched,
                mismatched_identifiers=mismatched,
                ambiguous_name_match=ambiguous_name_match,
                correction_options=ALL_CORRECTION_OPTIONS,
                message=f"Identity confirmation blocked ({'; '.join(reasons)}). Choose a correction option.",
            )

        return IdentityVerificationResponse(
            verified=True,
            blocked=False,
            matched_identifiers=matched,
            mismatched_identifiers=[],
            ambiguous_name_match=False,
            correction_options=[],
            message="Patient identity verified with >=2 matching identifiers.",
        )

    def resolve_identity(self, req: IdentityResolutionRequest) -> IdentityResolutionResponse:
        target = self._get_scoped_patient(req.persona_id, req.patient_ref)

        if req.action == "confirm_and_proceed":
            if not req.explicit_affirmation:
                raise _cap6_error(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    error="explicit_affirmation_required",
                    detail="confirm_and_proceed requires explicit_affirmation=true.",
                    fix="Set explicit_affirmation=true after ASHA confirms the patient.",
                    recovery="confirm_or_select_another_option",
                )
            return IdentityResolutionResponse(
                action="confirm_and_proceed",
                status="confirmed_by_asha",
                can_proceed=True,
                selected_patient=target,
                message=f"SIMULATION ONLY: ASHA explicitly affirmed identity for {target.patient_ref}.",
            )

        if req.action == "search_assigned_list":
            results = self.list_assigned(req.persona_id, req.search_query)
            return IdentityResolutionResponse(
                action="search_assigned_list",
                status="search_results_ready",
                can_proceed=False,
                search_results=results,
                message=f"Found {len(results)} assigned patient(s) for persona '{req.persona_id}'.",
            )

        # defer_visit
        deferred_id = f"def-{uuid4().hex[:8]}"
        now_utc = datetime.now(timezone.utc).isoformat()
        self._deferred_visits.append(
            {
                "id": deferred_id,
                "persona_id": req.persona_id,
                "patient_ref": target.patient_ref,
                "patient_name": target.patient_name,
                "programme": target.programme,
                "status": "deferred",
                "reason": "identity_not_confirmed",
                "note": req.defer_note or "Identity could not be confirmed",
                "created_at_utc": now_utc,
            }
        )
        return IdentityResolutionResponse(
            action="defer_visit",
            status="deferred",
            can_proceed=False,
            selected_patient=target,
            deferred_visit_id=deferred_id,
            message="SIMULATION ONLY: Visit deferred (reason: identity_not_confirmed).",
        )

    def list_deferred_visits(self, persona_id: str) -> list[dict]:
        """Return deferred visit records scoped to the given ASHA persona."""
        return [
            dict(item)
            for item in self._deferred_visits
            if item.get("persona_id") == persona_id
        ]

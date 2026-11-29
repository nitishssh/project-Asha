from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Literal

from fastapi import HTTPException, status

from ..schemas.day_plan import (
    DayPlanResponse,
    DayPlanSummaryCounts,
    DayPlanVisitItem,
)

DEFAULT_HOUSEHOLDS_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "households.json"

_PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}


class DayPlanService:
    """Loads persona-scoped day-plan visits strictly from synthetic households.json."""

    def __init__(self, households_path: Path | None = None) -> None:
        self._path = households_path or DEFAULT_HOUSEHOLDS_PATH

    def _load_households(self) -> list[dict]:
        raw = json.loads(self._path.read_text(encoding="utf-8"))
        return raw.get("households", [])

    def get_day_plan(
        self,
        persona_id: str,
        programme: Literal["ssbsk", "ncd"] | None = None,
        ward_or_facility: str | None = None,
        priority: Literal["high", "medium", "low"] | None = None,
        overdue_only: bool = False,
    ) -> DayPlanResponse:
        households = self._load_households()
        known_personas = {h["assigned_to"] for h in households}
        if persona_id not in known_personas:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "error": "unknown_persona",
                    "detail": f"Persona '{persona_id}' has no assigned caseload.",
                    "fix": f"Use a valid synthetic persona_id: {', '.join(sorted(known_personas))}.",
                    "recovery": "select_valid_demo_persona",
                },
            )

        all_persona_visits: list[DayPlanVisitItem] = []
        for h in households:
            if h.get("assigned_to") != persona_id:
                continue
            for v in h.get("scheduled_visits", []):
                if not isinstance(v, dict):
                    continue
                is_overdue = v.get("status") == "overdue"
                all_persona_visits.append(
                    DayPlanVisitItem(
                        visit_id=v["visit_id"],
                        patient_ref=v["patient_ref"],
                        patient_name=v["patient_name"],
                        age=v["age"],
                        household_id=v["household_id"],
                        ward_or_facility=v["ward_or_facility"],
                        programme=v["programme"],
                        deadline_utc=v["deadline_utc"],
                        is_overdue=is_overdue,
                        priority=v["priority"],
                        priority_rationale=v["priority_rationale"],
                        source_provenance=v["source_provenance"],
                        status=v["status"],
                    )
                )

        filtered = all_persona_visits
        if programme is not None:
            filtered = [v for v in filtered if v.programme == programme]
        if ward_or_facility is not None and ward_or_facility.strip():
            needle = ward_or_facility.strip().lower()
            filtered = [v for v in filtered if needle in v.ward_or_facility.lower()]
        if priority is not None:
            filtered = [v for v in filtered if v.priority == priority]
        if overdue_only:
            filtered = [v for v in filtered if v.is_overdue]

        # Deterministic sort: overdue first -> priority (high > medium > low) -> earliest deadline_utc
        filtered.sort(
            key=lambda item: (
                0 if item.is_overdue else 1,
                _PRIORITY_RANK[item.priority],
                item.deadline_utc,
            )
        )

        by_programme = {
            "ssbsk": sum(1 for v in filtered if v.programme == "ssbsk"),
            "ncd": sum(1 for v in filtered if v.programme == "ncd"),
        }
        counts = DayPlanSummaryCounts(
            total=len(filtered),
            overdue=sum(1 for v in filtered if v.is_overdue),
            due_today=sum(1 for v in filtered if v.status == "due"),
            completed=sum(1 for v in filtered if v.status == "completed"),
            by_programme=by_programme,
        )

        return DayPlanResponse(
            persona_id=persona_id,
            last_synced_utc=datetime.now(timezone.utc).isoformat(),
            filters_applied={
                "programme": programme,
                "ward_or_facility": ward_or_facility,
                "priority": priority,
                "overdue_only": overdue_only,
            },
            counts=counts,
            visits=filtered,
        )

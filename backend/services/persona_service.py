import json
from pathlib import Path

from fastapi import HTTPException, status

from ..schemas.personas import (
    DemoPersona,
    PersonaListResponse,
    PersonaSelectResponse,
)

DEFAULT_HOUSEHOLDS_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "households.json"

_PRIORITY_RANK = {"high": 0, "medium": 1, "low": 2}

_PERSONA_CATALOG = [
    {
        "persona_id": "demo_rural_1",
        "display_name": "Lakshmi (Rural ASHA)",
        "role": "asha",
        "setting": "rural",
        "area_label": "Rural North Block (Synthetic)",
    },
    {
        "persona_id": "demo_urban_1",
        "display_name": "Meera (Urban ASHA)",
        "role": "asha",
        "setting": "urban",
        "area_label": "Urban Kochi Ward 14 (Synthetic)",
    },
    {
        "persona_id": "demo_anm_1",
        "display_name": "ANM / CHO Inbox",
        "role": "anm",
        "setting": "facility",
        "area_label": "PHC Handover Queue (Simulation)",
    },
    {
        "persona_id": "demo_supervisor_1",
        "display_name": "Supervisor View",
        "role": "supervisor",
        "setting": "cluster",
        "area_label": "Cluster Audit & Gaps (Simulation)",
    },
]


class PersonaService:
    """Provides synthetic demo personas and resolves top assigned visit for <=2-tap launch."""

    def __init__(self, households_path: Path | None = None) -> None:
        self._path = households_path or DEFAULT_HOUSEHOLDS_PATH

    def _load_households(self) -> list[dict]:
        if not self._path.exists():
            return []
        raw = json.loads(self._path.read_text(encoding="utf-8"))
        return raw.get("households", [])

    def _resolve_primary_visit(
        self, persona_id: str, households: list[dict]
    ) -> tuple[int, str | None, str | None]:
        assigned = [h for h in households if h.get("assigned_to") == persona_id]
        if not assigned:
            return 0, None, None

        visits: list[dict] = []
        for h in assigned:
            for v in h.get("scheduled_visits", []):
                if isinstance(v, dict):
                    visits.append(v)

        if not visits:
            return len(assigned), assigned[0].get("patient_ref"), None

        visits.sort(
            key=lambda v: (
                0 if v.get("status") == "overdue" else 1,
                _PRIORITY_RANK.get(v.get("priority", "medium"), 1),
                v.get("deadline_utc", ""),
            )
        )
        top = visits[0]
        return len(assigned), top.get("patient_ref"), top.get("visit_id")

    def list_personas(self) -> PersonaListResponse:
        households = self._load_households()
        personas: list[DemoPersona] = []
        for entry in _PERSONA_CATALOG:
            count, primary_ref, _ = self._resolve_primary_visit(
                entry["persona_id"], households
            )
            personas.append(
                DemoPersona(
                    **entry,
                    assigned_household_count=count,
                    primary_patient_ref=primary_ref,
                )
            )
        return PersonaListResponse(personas=personas)

    def select_persona(self, persona_id: str) -> PersonaSelectResponse:
        households = self._load_households()
        entry = next(
            (p for p in _PERSONA_CATALOG if p["persona_id"] == persona_id), None
        )
        if entry is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "error": "persona_not_found",
                    "detail": f"Demo persona '{persona_id}' does not exist.",
                    "fix": "Select one of the synthetic demo personas",
                    "recovery": "list_personas",
                },
            )

        count, primary_ref, primary_visit_id = self._resolve_primary_visit(
            persona_id, households
        )
        persona = DemoPersona(
            **entry,
            assigned_household_count=count,
            primary_patient_ref=primary_ref,
        )
        return PersonaSelectResponse(
            persona=persona,
            primary_patient_ref=primary_ref,
            primary_visit_id=primary_visit_id,
            taps_used=1,
            taps_to_voice_capture=2 if entry["role"] == "asha" else 0,
        )

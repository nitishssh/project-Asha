import json
from pathlib import Path
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel

from .auth import Worker


class Assignment(BaseModel):
    patient_reference: str
    programme: Literal["newborn", "ncd"]


HOUSEHOLDS = Path(__file__).resolve().parent / "fixtures" / "households.json"
PERSONA_WORKERS = {"demo_rural_1": "worker-rural-001", "demo_urban_1": "worker-urban-001"}
PROGRAMMES = {"ssbsk": "newborn", "ncd": "ncd"}


def _load_assignments() -> dict[str, dict[str, str]]:
    assignments = {
        "worker-rural-001": {"SYN-NB-001": "newborn", "SYN-NCD-002": "ncd"},
        "worker-urban-001": {"SYN-NB-003": "newborn", "SYN-NCD-004": "ncd"},
    }
    # The demo caseload the PWA shows (A001-A006 rural, U001-U006 urban).
    for household in json.loads(HOUSEHOLDS.read_text(encoding="utf-8"))["households"]:
        worker = PERSONA_WORKERS.get(household["assigned_to"])
        programme = PROGRAMMES.get(household["programme"])
        if worker and programme:
            assignments[worker][household["patient_ref"]] = programme
    return assignments


ASSIGNMENTS = _load_assignments()


def assigned_patient(reference: str, worker: Worker) -> Assignment:
    programme = ASSIGNMENTS.get(worker.id, {}).get(reference)
    if programme is None:
        raise HTTPException(404, "Assigned patient not found")
    return Assignment(patient_reference=reference, programme=programme)

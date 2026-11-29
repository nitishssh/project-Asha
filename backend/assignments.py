from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel

from .auth import Worker


class Assignment(BaseModel):
    patient_reference: str
    programme: Literal["newborn", "ncd"]


ASSIGNMENTS = {
    "worker-rural-001": {"SYN-NB-001": "newborn", "SYN-NCD-002": "ncd"},
    "worker-urban-001": {"SYN-NB-003": "newborn", "SYN-NCD-004": "ncd"},
}


def assigned_patient(reference: str, worker: Worker) -> Assignment:
    programme = ASSIGNMENTS.get(worker.id, {}).get(reference)
    if programme is None:
        raise HTTPException(404, "Assigned patient not found")
    return Assignment(patient_reference=reference, programme=programme)

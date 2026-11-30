"""Persona-scoped patient assignment lookup and >=2 identifier identity gate."""

from functools import lru_cache

from fastapi import APIRouter, Depends, Query

from ..schemas.patients import (
    IdentityResolutionRequest,
    IdentityResolutionResponse,
    IdentityVerificationRequest,
    IdentityVerificationResponse,
    PatientSearchResponse,
)
from ..services.patient_identity import PatientIdentityService

router = APIRouter(prefix="/patients", tags=["patients"])


@lru_cache(maxsize=1)
def get_patient_identity_service() -> PatientIdentityService:
    return PatientIdentityService()


@router.get("/assigned", response_model=PatientSearchResponse)
def get_assigned_patients(
    persona_id: str = Query(..., min_length=1),
    q: str | None = Query(default=None),
    service: PatientIdentityService = Depends(get_patient_identity_service),
) -> PatientSearchResponse:
    patients = service.list_assigned(persona_id=persona_id, query=q)
    return PatientSearchResponse(
        persona_id=persona_id,
        query=q,
        total=len(patients),
        patients=patients,
    )


@router.post("/verify-identity", response_model=IdentityVerificationResponse)
def verify_patient_identity(
    req: IdentityVerificationRequest,
    service: PatientIdentityService = Depends(get_patient_identity_service),
) -> IdentityVerificationResponse:
    return service.verify_identity(req)


@router.post("/resolve-identity", response_model=IdentityResolutionResponse)
def resolve_patient_identity(
    req: IdentityResolutionRequest,
    service: PatientIdentityService = Depends(get_patient_identity_service),
) -> IdentityResolutionResponse:
    return service.resolve_identity(req)

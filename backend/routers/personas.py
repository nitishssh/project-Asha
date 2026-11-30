"""Synthetic demo persona selection API (<=2-tap UX constraint)."""

from functools import lru_cache

from fastapi import APIRouter, Depends

from ..schemas.personas import PersonaListResponse, PersonaSelectResponse
from ..services.persona_service import PersonaService

router = APIRouter(prefix="/personas", tags=["personas"])


@lru_cache(maxsize=1)
def get_persona_service() -> PersonaService:
    return PersonaService()


@router.get("", response_model=PersonaListResponse)
def list_demo_personas(
    service: PersonaService = Depends(get_persona_service),
) -> PersonaListResponse:
    return service.list_personas()


@router.post("/{persona_id}/select", response_model=PersonaSelectResponse)
def select_demo_persona(
    persona_id: str,
    service: PersonaService = Depends(get_persona_service),
) -> PersonaSelectResponse:
    return service.select_persona(persona_id)

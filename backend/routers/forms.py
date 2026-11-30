"""Programme checklist template and validation endpoints (SSBSK & NCD/CBAC)."""

from functools import lru_cache

from fastapi import APIRouter, Depends

from ..schemas.forms import (
    ChecklistValidationRequest,
    ChecklistValidationResponse,
    ProgrammeFormTemplateResponse,
)
from ..services.form_templates import FormTemplateService

router = APIRouter(prefix="/forms", tags=["forms"])


@lru_cache(maxsize=1)
def get_form_template_service() -> FormTemplateService:
    return FormTemplateService()


@router.get("/{programme}", response_model=ProgrammeFormTemplateResponse)
def get_programme_form(
    programme: str,
    service: FormTemplateService = Depends(get_form_template_service),
) -> ProgrammeFormTemplateResponse:
    return service.get_template(programme)


@router.post("/{programme}/validate", response_model=ChecklistValidationResponse)
def validate_programme_form(
    programme: str,
    req: ChecklistValidationRequest,
    service: FormTemplateService = Depends(get_form_template_service),
) -> ChecklistValidationResponse:
    return service.validate_entries(programme, req)

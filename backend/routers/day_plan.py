"""Persona-scoped Day Plan API (assigned visits, priority, deadline, last-sync)."""

from functools import lru_cache
from typing import Literal

from fastapi import APIRouter, Depends, Query

from ..schemas.day_plan import DayPlanResponse
from ..services.day_plan_service import DayPlanService

router = APIRouter(prefix="/day-plan", tags=["day-plan"])


@lru_cache(maxsize=1)
def get_day_plan_service() -> DayPlanService:
    return DayPlanService()


@router.get("", response_model=DayPlanResponse)
def get_day_plan(
    persona_id: str = Query(..., min_length=1),
    programme: Literal["ssbsk", "ncd"] | None = Query(default=None),
    ward_or_facility: str | None = Query(default=None),
    priority: Literal["high", "medium", "low"] | None = Query(default=None),
    overdue_only: bool = Query(default=False),
    service: DayPlanService = Depends(get_day_plan_service),
) -> DayPlanResponse:
    return service.get_day_plan(
        persona_id=persona_id,
        programme=programme,
        ward_or_facility=ward_or_facility,
        priority=priority,
        overdue_only=overdue_only,
    )

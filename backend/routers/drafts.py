"""Structured draft review endpoints (utterance excerpt, inline edits, 'Not captured', confirmation audit)."""

from functools import lru_cache

from fastapi import APIRouter, Depends

from ..schemas.draft_review import (
    CreateDraftReviewRequest,
    DraftReviewResponse,
    EditDraftFieldRequest,
)
from ..services.draft_review_service import DraftReviewService

router = APIRouter(prefix="/drafts", tags=["drafts"])


@lru_cache(maxsize=1)
def get_draft_review_service() -> DraftReviewService:
    return DraftReviewService()


@router.post("/review", response_model=DraftReviewResponse)
def create_review_draft(
    req: CreateDraftReviewRequest,
    service: DraftReviewService = Depends(get_draft_review_service),
) -> DraftReviewResponse:
    return service.create_draft(req)


@router.get("/{draft_id}", response_model=DraftReviewResponse)
def get_review_draft(
    draft_id: str,
    service: DraftReviewService = Depends(get_draft_review_service),
) -> DraftReviewResponse:
    return service.get_draft(draft_id)


@router.patch("/{draft_id}/fields", response_model=DraftReviewResponse)
def edit_or_confirm_draft_field(
    draft_id: str,
    req: EditDraftFieldRequest,
    service: DraftReviewService = Depends(get_draft_review_service),
) -> DraftReviewResponse:
    return service.edit_or_confirm_field(draft_id, req)

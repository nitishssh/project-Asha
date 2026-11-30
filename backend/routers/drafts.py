"""Structured draft review endpoints (utterance excerpt, inline edits, 'Not captured', confirmation audit)."""

from datetime import datetime, timezone
from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, status

from ..auth import Worker, current_worker, require_scope
from ..mock_connectors import MockConnector, SimulationStatus, simulate
from ..schemas.draft_review import (
    CreateDraftReviewRequest,
    DraftReviewResponse,
    EditDraftFieldRequest,
    SubmissionResponse,
    SubmitDraftRequest,
)
from ..schemas.patients import IdentityVerificationRequest
from ..services.draft_review_service import DraftReviewService
from ..services.form_templates import FormTemplateService
from ..services.patient_identity import PatientIdentityService
from ..services.submission_gates import evaluate_submission_gates
from .patients import get_patient_identity_service

CONNECTORS = {"ncd": MockConnector.shaili_ncd, "ssbsk": MockConnector.ssbsk_anm}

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


@lru_cache(maxsize=1)
def get_form_template_service() -> FormTemplateService:
    return FormTemplateService()


def _blocked(status_code: int, error: str, detail: str, fix: str, recovery: str, **extra) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={"error": error, "detail": detail, "fix": fix, "recovery": recovery, **extra},
    )


@router.post("/{draft_id}/submit", response_model=SubmissionResponse)
def submit_draft(
    draft_id: str,
    req: SubmitDraftRequest,
    worker: Worker = Depends(current_worker),
    drafts: DraftReviewService = Depends(get_draft_review_service),
    identities: PatientIdentityService = Depends(get_patient_identity_service),
    forms: FormTemplateService = Depends(get_form_template_service),
) -> SubmissionResponse:
    """Run every safety gate on the server, then hand the record to the simulated connector."""
    require_scope(worker, "visit:draft")
    draft = drafts.get_draft(draft_id)

    persona_id = f"demo_{worker.persona}_1"
    if draft.worker_id != persona_id:
        raise _blocked(
            status.HTTP_403_FORBIDDEN, "draft_not_owned",
            f"Draft '{draft_id}' belongs to another worker.",
            "Submit only drafts you created.", "open_own_draft",
        )

    previous = drafts.get_submission(draft_id)
    if previous is not None:
        raise _blocked(
            status.HTTP_409_CONFLICT, "draft_already_submitted",
            f"Draft '{draft_id}' was already submitted at {previous.submitted_at}.",
            "Nothing to do; the earlier simulated receipt stands.", "show_existing_receipt",
            receipt=previous.receipt.model_dump(mode="json"),
        )

    # Raises 404/403 when the patient is unknown or outside this worker's caseload.
    identity = identities.verify_identity(IdentityVerificationRequest(
        persona_id=persona_id,
        patient_ref=draft.patient_reference,
        provided_identifiers=req.provided_identifiers,
    ))
    specs = {spec.name: spec for spec in forms.get_template(draft.programme).fields}
    failures = evaluate_submission_gates(draft, specs, forms._validate_typed_value, identity)
    if failures:
        raise _blocked(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "submission_blocked",
            f"Submission blocked by {len(failures)} safety gate failure(s).",
            "Confirm the patient's identity, then capture and confirm each listed field.",
            "resolve_blocked_fields",
            failures=[failure.to_dict() for failure in failures],
        )

    submission = SubmissionResponse(
        draft_id=draft_id,
        patient_reference=draft.patient_reference,
        programme=draft.programme,
        submitted_at=datetime.now(timezone.utc).isoformat(),
        submitted_by=worker.id,
        receipt=simulate(CONNECTORS[draft.programme], SimulationStatus.delivered),
    )
    drafts.record_submission(submission)
    return submission

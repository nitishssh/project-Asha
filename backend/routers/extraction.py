"""Observation extraction."""

import logging
import os
import re
import time
from collections import defaultdict, deque
from functools import lru_cache
from threading import Lock
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from typing import Annotated

from ..assignments import assigned_patient
from ..auth import Worker, current_worker, require_scope
from ..services.claude_extractor import ClaudeExtractor, ExtractionUnavailable, claude_configured
from ..services.openai_extractor import OpenAIExtractor, openai_configured


logger = logging.getLogger(__name__)
router = APIRouter(tags=["extraction"])

_RATE_LIMIT = int(os.getenv("MAX_EXTRACT_CALLS_PER_SESSION", "50"))
_RATE_WINDOW_SECONDS = 1800
_extract_calls: dict[str, deque[float]] = defaultdict(deque)
_extract_calls_lock = Lock()


def _check_extract_rate_limit(worker_id: str) -> None:
    now = time.monotonic()
    with _extract_calls_lock:
        calls = _extract_calls[worker_id]
        while calls and now - calls[0] >= _RATE_WINDOW_SECONDS:
            calls.popleft()
        if len(calls) >= _RATE_LIMIT:
            raise HTTPException(
                status_code=429,
                detail={
                    "error": "extract_rate_limited",
                    "detail": "Extraction call limit reached for this session window.",
                    "recovery": "switch_to_typed_fallback_or_retry_later",
                    "retry_after_seconds": max(1, int(_RATE_WINDOW_SECONDS - (now - calls[0]))),
                },
                headers={"Retry-After": str(max(1, int(_RATE_WINDOW_SECONDS - (now - calls[0]))))},
            )
        calls.append(now)

Programme = Literal["newborn", "ncd"]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
WEIGHT = re.compile(r"(?<![\w.+/-])([0-9]{1,3}(?:\.[0-9]{1,3})?)\s*kg(?![\w/])", re.I)
BP = re.compile(r"(?<![\w.+/-])([1-9][0-9]{0,2})\s*/\s*([1-9][0-9]{0,2})(?![\d.])\s*(mm\s*hg\b)?", re.I)


class ExtractionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    programme: Programme
    patient_reference: str = Field(min_length=1, max_length=64)
    utterance: Text


class ExtractionDraft(BaseModel):
    schema_version: Literal["1.0"] = "1.0"
    simulation_only: Literal[True] = True
    programme: Programme
    patient_reference: str
    original_utterance: str
    extractor: Literal["openai", "claude", "rules", "rules_fallback"] = "rules"
    fallback_reason: str | None = None
    fields: dict[str, str | None]
    evidence: dict[str, str] = Field(default_factory=dict)
    missing_required_fields: list[str]
    needs_confirmation: list[str]


def extract_measurement(programme: Programme, text: str) -> dict[str, str | None]:
    """Regex fallback. Returns the same form field names the Claude path uses."""
    if programme == "newborn":
        weights = {weight for weight in WEIGHT.findall(text) if float(weight) > 0}
        return {"weight": next(iter(weights)) if len(weights) == 1 else None}

    readings = BP.findall(text)
    values = {(systolic, diastolic) for systolic, diastolic, _ in readings}
    if len(values) != 1 or not any(unit for _, _, unit in readings):
        return {"BP_systolic": None, "BP_diastolic": None}
    systolic, diastolic = next(iter(values))
    return {"BP_systolic": systolic, "BP_diastolic": diastolic}


@lru_cache(maxsize=1)
def _claude_extractor() -> ClaudeExtractor:
    return ClaudeExtractor()


@lru_cache(maxsize=1)
def _openai_extractor() -> OpenAIExtractor:
    return OpenAIExtractor()


def get_extractor() -> ClaudeExtractor | OpenAIExtractor | None:
    """Use the explicitly configured provider, then OpenAI, then Claude, then rules."""
    mode = os.getenv("ASHA_EXTRACTOR", "").strip().lower()
    if openai_configured():
        try:
            return _openai_extractor()
        except Exception as exc:
            logger.error("OpenAI client could not start; using regex rules: %s", exc)
            return None
    if not claude_configured():
        return None
    try:
        return _claude_extractor()
    except Exception as exc:  # e.g. ASHA_EXTRACTOR=claude with no usable credentials
        logger.error("Claude client could not start; using regex rules: %s", exc)
        return None


def rules_draft(request: ExtractionRequest, programme: Programme, patient_reference: str) -> ExtractionDraft:
    fields = extract_measurement(programme, request.utterance)
    return ExtractionDraft(
        programme=programme,
        patient_reference=patient_reference,
        original_utterance=request.utterance,
        fields=fields,
        missing_required_fields=[name for name, value in fields.items() if value is None],
        needs_confirmation=list(fields),
    )


@router.post("/extract", response_model=ExtractionDraft)
def extract(
    request: ExtractionRequest,
    worker: Worker = Depends(current_worker),
    extractor: ClaudeExtractor | OpenAIExtractor | None = Depends(get_extractor),
) -> ExtractionDraft:
    require_scope(worker, "visit:draft")
    _check_extract_rate_limit(worker.id)
    assignment = assigned_patient(request.patient_reference, worker)
    if assignment.programme != request.programme:
        raise HTTPException(422, "Programme does not match assignment")

    if extractor is None:
        return rules_draft(request, assignment.programme, assignment.patient_reference)

    try:
        result = extractor.extract(assignment.programme, request.utterance)
    except ExtractionUnavailable as exc:
        logger.warning("Model extraction unavailable (%s); using regex rules", exc)
        draft = rules_draft(request, assignment.programme, assignment.patient_reference)
        return draft.model_copy(update={"extractor": "rules_fallback", "fallback_reason": str(exc)})

    return ExtractionDraft(
        extractor="openai" if isinstance(extractor, OpenAIExtractor) else "claude",
        programme=assignment.programme,
        patient_reference=assignment.patient_reference,
        original_utterance=request.utterance,
        fields=result.fields,
        evidence=result.evidence,
        missing_required_fields=result.missing_required_fields,
        needs_confirmation=result.needs_confirmation,
    )

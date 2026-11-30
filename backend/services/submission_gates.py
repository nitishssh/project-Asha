"""Server-side safety gates that every draft must pass before a simulated submission.

The PWA and Android apps run the same checks for fast feedback, but the server is
the authority: a client bug or a direct API call must not be able to skip them.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass

from ..schemas.draft_review import DraftFieldItem, DraftReviewResponse
from ..schemas.forms import ChecklistFieldSpec
from ..schemas.patients import IdentityVerificationResponse

Validator = Callable[[ChecklistFieldSpec, str, str | None], str | None]


@dataclass(frozen=True)
class GateFailure:
    gate: str
    field: str | None
    detail: str

    def to_dict(self) -> dict[str, str | None]:
        return asdict(self)


def _field_failures(
    field: DraftFieldItem,
    spec: ChecklistFieldSpec | None,
    validate: Validator,
    sex: str | None,
) -> list[GateFailure]:
    name = field.field
    if field.status == "not_captured":
        if field.required:
            return [GateFailure("required_field_missing", name, f"{field.label} is required but was not captured.")]
        return []

    if field.status == "not_assessed":
        # Deliberately no confirmation check: "not assessed" records that nothing was
        # measured, so there is no value to confirm. Fields that must be measured
        # (allow_not_assessed=False, e.g. newborn weight) are blocked here instead.
        if spec is not None and not spec.allow_not_assessed:
            return [GateFailure("not_assessed_not_allowed", name, f"{field.label} must be measured; 'not assessed' is not allowed.")]
        return []

    failures = []
    if spec is not None and field.value is not None:
        error = validate(spec, field.value, sex)
        if error:
            failures.append(GateFailure("invalid_value", name, f"{field.label}: {error}"))
    # Critical fields need an explicit, timestamped confirmation (#31); any field the
    # review flow still marks as unconfirmed blocks too.
    if field.needs_confirmation or (field.critical and not field.confirmed_at):
        failures.append(GateFailure("unconfirmed_field", name, f"Confirm {field.label} before submitting."))
    return failures


def evaluate_submission_gates(
    draft: DraftReviewResponse,
    specs: dict[str, ChecklistFieldSpec],
    validate: Validator,
    identity: IdentityVerificationResponse,
) -> list[GateFailure]:
    """Return every reason the draft cannot be submitted (empty list means it can)."""
    failures: list[GateFailure] = []

    if not identity.verified:
        failures.append(GateFailure("identity_not_verified", None, identity.message))

    sex = next((f.value for f in draft.fields if f.field == "sex" and f.value), None)
    for field in draft.fields:
        failures.extend(_field_failures(field, specs.get(field.field), validate, sex))
    return failures

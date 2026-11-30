from datetime import date
import json
from pathlib import Path
from typing import Any

from fastapi import HTTPException, status

from ..schemas.forms import (
    CbacAssessmentSummary,
    ChecklistEntryInput,
    ChecklistFieldSpec,
    ChecklistValidationRequest,
    ChecklistValidationResponse,
    InvalidFieldDetail,
    ProgrammeFormTemplateResponse,
)

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"

_TEMPLATE_PATHS = {
    "ncd": FIXTURES_DIR / "cbac_fields.json",
    "ssbsk": FIXTURES_DIR / "ssbsk_fields.json",
}


class FormTemplateService:
    """Loads programme checklist fixtures and enforces required/optional, not_assessed, and critical gates."""

    def _load_raw_template(self, programme: str) -> dict[str, Any]:
        path = _TEMPLATE_PATHS.get(programme)
        if path is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={
                    "error": "unknown_programme",
                    "detail": f"Programme '{programme}' is not supported.",
                    "fix": "Use 'ssbsk' or 'ncd'.",
                    "recovery": "select_supported_programme",
                },
            )
        return json.loads(path.read_text(encoding="utf-8"))

    def get_template(self, programme: str) -> ProgrammeFormTemplateResponse:
        raw = self._load_raw_template(programme)
        fields = [ChecklistFieldSpec(**f) for f in raw["fields"]]
        return ProgrammeFormTemplateResponse(
            programme=raw["programme"],
            title=raw["title"],
            schema_version=raw["schema_version"],
            required_count=sum(1 for f in fields if f.required),
            optional_count=sum(1 for f in fields if not f.required),
            nhm_source=raw.get("nhm_source"),
            part_a_scoring=raw.get("part_a_scoring"),
            fields=fields,
        )

    def _validate_typed_value(
        self, spec: ChecklistFieldSpec, raw_str: str, submitted_sex: str | None
    ) -> str | None:
        if spec.type == "number":
            try:
                num = float(raw_str)
            except ValueError:
                return f"Expected numeric value, got '{raw_str}'."
            if num <= 0:
                return "Numeric measurement must be greater than 0."
        elif spec.type == "enum" and spec.allowed_values is not None:
            if raw_str not in spec.allowed_values:
                return f"Value '{raw_str}' not in allowed values: {', '.join(spec.allowed_values)}."
            if spec.applicability == "women_only" and submitted_sex == "male" and raw_str == "yes":
                return "Women-only screening symptom cannot be 'yes' when sex is 'male'."
        elif spec.type == "date":
            try:
                date.fromisoformat(raw_str)
            except ValueError:
                return "Date must be ISO-8601 format (YYYY-MM-DD)."
        return None

    def _score_waist(
        self, waist_str: str | None, sex: str | None, scoring_cfg: dict[str, Any]
    ) -> tuple[int, str | None]:
        if waist_str is None or waist_str.lower() == "not_assessed":
            return 0, "waist_circumference"
        tiers = scoring_cfg.get("waist_thresholds_cm", {}).get(sex or "")
        if not tiers:
            return 0, "sex"
        waist = float(waist_str)
        for tier in tiers:
            limit = tier["max_inclusive"]
            if limit is None or waist <= float(limit):
                return int(tier["score"]), None
        return 0, "waist_circumference"

    def _compute_cbac_assessment(
        self,
        raw_template: dict[str, Any],
        fields: list[ChecklistFieldSpec],
        valid_values: dict[str, str],
    ) -> CbacAssessmentSummary:
        """Compute NHM §5 CBAC Part A risk score and Part B symptom referral triggers."""
        scoring_cfg = raw_template.get("part_a_scoring") or {}
        max_score = int(scoring_cfg.get("max_score", 10))
        high_risk_threshold = int(scoring_cfg.get("high_risk_threshold", 4))
        part_a_score = 0
        missing_for_scoring: list[str] = []

        for spec in fields:
            if spec.cbac_section != "part_a_risk_assessment":
                continue
            val = valid_values.get(spec.name)
            if spec.name == "waist_circumference":
                points, missing_field = self._score_waist(
                    val, valid_values.get("sex"), scoring_cfg
                )
                part_a_score += points
                if missing_field is not None:
                    missing_for_scoring.append(missing_field)
                continue

            if val is None or val.lower() == "not_assessed" or val not in (spec.scoring or {}):
                missing_for_scoring.append(spec.name)
            else:
                part_a_score += int((spec.scoring or {})[val])

        part_b_triggers = [
            spec.name
            for spec in fields
            if spec.referral_trigger and valid_values.get(spec.name) in spec.referral_trigger
        ]
        high_risk_flagged = part_a_score > high_risk_threshold
        return CbacAssessmentSummary(
            part_a_score=part_a_score,
            part_a_max_score=max_score,
            high_risk_threshold=high_risk_threshold,
            high_risk_flagged=high_risk_flagged,
            score_complete=len(missing_for_scoring) == 0,
            missing_for_scoring=missing_for_scoring,
            part_b_referral_triggers=part_b_triggers,
            referral_recommended=high_risk_flagged or len(part_b_triggers) > 0,
        )

    def _submitted_sex(self, entries: list[ChecklistEntryInput]) -> str | None:
        sex: str | None = None
        for entry in entries:
            if entry.field == "sex":
                sex = str(entry.value).strip()
        return sex

    def validate_entries(
        self,
        programme: str,
        req: ChecklistValidationRequest,
    ) -> ChecklistValidationResponse:
        raw_template = self._load_raw_template(programme)
        fields = [ChecklistFieldSpec(**f) for f in raw_template["fields"]]
        spec_by_name = {f.name: f for f in fields}
        submitted_sex = self._submitted_sex(req.entries)

        seen_fields: set[str] = set()
        unknown_fields: list[str] = []
        invalid_fields: list[InvalidFieldDetail] = []
        not_assessed_fields: list[str] = []
        unconfirmed_critical_fields: list[str] = []
        valid_values: dict[str, str] = {}

        for entry in req.entries:
            spec = spec_by_name.get(entry.field)
            if spec is None:
                unknown_fields.append(entry.field)
                continue

            seen_fields.add(entry.field)
            raw_str = str(entry.value).strip()

            if raw_str == "":
                invalid_fields.append(
                    InvalidFieldDetail(field=entry.field, reason="Value cannot be empty.")
                )
                continue

            if raw_str.lower() == "not_assessed":
                if not spec.allow_not_assessed:
                    invalid_fields.append(
                        InvalidFieldDetail(
                            field=entry.field,
                            reason="'not_assessed' is not permitted for this field.",
                        )
                    )
                else:
                    not_assessed_fields.append(entry.field)
                    valid_values[entry.field] = "not_assessed"
                continue

            error_reason = self._validate_typed_value(spec, raw_str, submitted_sex)
            if error_reason is not None:
                invalid_fields.append(InvalidFieldDetail(field=entry.field, reason=error_reason))
                continue

            valid_values[entry.field] = raw_str
            if spec.critical and not entry.confirmed:
                unconfirmed_critical_fields.append(entry.field)

        missing_required_fields = [
            f.name for f in fields if f.required and f.name not in seen_fields
        ]

        valid = (
            len(missing_required_fields) == 0
            and len(unconfirmed_critical_fields) == 0
            and len(invalid_fields) == 0
            and len(unknown_fields) == 0
        )

        cbac_assessment = (
            self._compute_cbac_assessment(raw_template, fields, valid_values)
            if programme == "ncd"
            else None
        )

        return ChecklistValidationResponse(
            programme=raw_template["programme"],
            schema_version=raw_template["schema_version"],
            valid_for_submission=valid,
            missing_required_fields=missing_required_fields,
            unconfirmed_critical_fields=unconfirmed_critical_fields,
            invalid_fields=invalid_fields,
            not_assessed_fields=not_assessed_fields,
            unknown_fields=unknown_fields,
            cbac_assessment=cbac_assessment,
        )

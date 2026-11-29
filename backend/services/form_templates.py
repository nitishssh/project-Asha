from datetime import date
import json
from pathlib import Path

from fastapi import HTTPException, status

from ..schemas.forms import (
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

    def get_template(self, programme: str) -> ProgrammeFormTemplateResponse:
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
        raw = json.loads(path.read_text(encoding="utf-8"))
        fields = [ChecklistFieldSpec(**f) for f in raw["fields"]]
        return ProgrammeFormTemplateResponse(
            programme=raw["programme"],
            title=raw["title"],
            schema_version=raw["schema_version"],
            required_count=sum(1 for f in fields if f.required),
            optional_count=sum(1 for f in fields if not f.required),
            fields=fields,
        )

    def validate_entries(
        self,
        programme: str,
        req: ChecklistValidationRequest,
    ) -> ChecklistValidationResponse:
        template = self.get_template(programme)
        spec_by_name = {f.name: f for f in template.fields}

        seen_fields: set[str] = set()
        unknown_fields: list[str] = []
        invalid_fields: list[InvalidFieldDetail] = []
        not_assessed_fields: list[str] = []
        unconfirmed_critical_fields: list[str] = []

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
                continue

            # Type & domain validation
            if spec.type == "number":
                try:
                    num = float(raw_str)
                except ValueError:
                    invalid_fields.append(
                        InvalidFieldDetail(
                            field=entry.field,
                            reason=f"Expected numeric value, got '{raw_str}'.",
                        )
                    )
                    continue
                if num <= 0:
                    invalid_fields.append(
                        InvalidFieldDetail(
                            field=entry.field,
                            reason="Numeric measurement must be greater than 0.",
                        )
                    )
                    continue
            elif spec.type == "enum" and spec.allowed_values is not None:
                if raw_str not in spec.allowed_values:
                    invalid_fields.append(
                        InvalidFieldDetail(
                            field=entry.field,
                            reason=f"Value '{raw_str}' not in allowed values: {', '.join(spec.allowed_values)}.",
                        )
                    )
                    continue
            elif spec.type == "date":
                try:
                    date.fromisoformat(raw_str)
                except ValueError:
                    invalid_fields.append(
                        InvalidFieldDetail(
                            field=entry.field,
                            reason="Date must be ISO-8601 format (YYYY-MM-DD).",
                        )
                    )
                    continue

            if spec.critical and not entry.confirmed:
                unconfirmed_critical_fields.append(entry.field)

        missing_required_fields = [
            f.name for f in template.fields if f.required and f.name not in seen_fields
        ]

        valid = (
            len(missing_required_fields) == 0
            and len(unconfirmed_critical_fields) == 0
            and len(invalid_fields) == 0
            and len(unknown_fields) == 0
        )

        return ChecklistValidationResponse(
            programme=template.programme,
            schema_version=template.schema_version,
            valid_for_submission=valid,
            missing_required_fields=missing_required_fields,
            unconfirmed_critical_fields=unconfirmed_critical_fields,
            invalid_fields=invalid_fields,
            not_assessed_fields=not_assessed_fields,
            unknown_fields=unknown_fields,
        )

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator


SCHEMA = json.loads(
    (Path(__file__).resolve().parents[1] / "fixtures" / "mock_schemas.json").read_text()
)
VALIDATOR = Draft202012Validator(SCHEMA)
EXAMPLES = [
    example
    for definition in SCHEMA["$defs"].values()
    for example in definition.get("examples", [])
]


def test_schema_uses_valid_draft_2020_12_keywords():
    Draft202012Validator.check_schema(SCHEMA)


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda example: example["request_id"])
def test_documented_receipts_validate(example):
    VALIDATOR.validate(example)


@pytest.mark.parametrize("changes", [
    {"simulation_only": False},
    {"status": "accepted"},
    {"patient_name": "Demo"},
    {"connector": "unknown"},
    {"request_id": "non-synthetic-id"},
    {"message": "Delivered to a real system"},
])
def test_rejects_invalid_receipts(changes):
    assert not VALIDATOR.is_valid({**EXAMPLES[0], **changes})


@pytest.mark.parametrize("field", [
    "connector", "simulation_only", "status", "request_id", "message",
])
def test_requires_receipt_fields(field):
    receipt = EXAMPLES[0].copy()
    del receipt[field]
    assert not VALIDATOR.is_valid(receipt)

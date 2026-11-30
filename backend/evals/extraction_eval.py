"""Score extraction predictions against the 20 synthetic ASHA utterances.

Usage:
  python backend/evals/extraction_eval.py --predictions predictions.json

The predictions file is a JSON object keyed by fixture id. Each value is the
structured extraction returned by the provider. The runner scores only the
dimensions declared by each fixture and exits non-zero below the 90% gate.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

FIXTURE = Path(__file__).with_name("utterances.json")
GATE = 0.90


def expected_dimensions(expected: dict[str, Any]) -> list[tuple[str, str, Any]]:
    dimensions: list[tuple[str, str, Any]] = []
    for key, value in expected.items():
        if key in {"needs_confirmation", "correction", "negation"} and value is None:
            continue
        if key.startswith("field_"):
            suffix = key.removeprefix("field_")
            dimensions.append(("field", suffix, value))
        elif key.startswith("value_"):
            suffix = key.removeprefix("value_")
            dimensions.append(("value", suffix, value))
        elif key.startswith("unit_"):
            suffix = key.removeprefix("unit_")
            dimensions.append(("unit", suffix, value))
        elif key in {"field", "value", "unit", "action", "target", "reason", "dose", "frequency", "next_visit"}:
            dimensions.append((key, "", value))
        elif key in {"negation", "correction"} and value is not None:
            dimensions.append((key, "", value))
    return dimensions


def prediction_dimensions(prediction: dict[str, Any]) -> dict[str, Any]:
    """Accept either the API's fields map or a flat scorer prediction."""
    fields = prediction.get("fields", prediction)
    dimensions: dict[str, Any] = {}
    for key, value in fields.items():
        if key in {"needs_confirmation", "missing_required_fields", "evidence"}:
            continue
        dimensions[key] = value
    return dimensions


def score(fixtures: list[dict[str, Any]], predictions: dict[str, dict[str, Any]]) -> tuple[int, int, list[str]]:
    passed = total = 0
    failures: list[str] = []
    for item in fixtures:
        expected = expected_dimensions(item["expected"])
        actual = prediction_dimensions(predictions.get(item["id"], {}))
        for dimension, suffix, wanted in expected:
            total += 1
            field_name = wanted if dimension == "field" else None
            if dimension == "value":
                field_name = next((value for kind, key, value in expected if kind == "field" and key == suffix), suffix)
            if dimension == "unit":
                field_name = next((value for kind, key, value in expected if kind == "field" and key == suffix), suffix) + "_unit"
            if dimension == "field":
                actual_value = field_name if field_name in actual else None
                passed_dimension = actual_value == wanted
            else:
                actual_value = actual.get(field_name or dimension)
                passed_dimension = actual_value == wanted
            if passed_dimension:
                passed += 1
            else:
                failures.append(f"{item['id']} {dimension}: expected {wanted!r}, got {actual_value!r}")
    return passed, total, failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--predictions", type=Path, help="JSON object keyed by fixture id")
    parser.add_argument("--local-api", action="store_true", help="Run the local FastAPI extractor for every fixture")
    parser.add_argument("--use-configured-provider", action="store_true", help="With --local-api, use configured Claude instead of rules")
    args = parser.parse_args()
    fixtures = json.loads(FIXTURE.read_text(encoding="utf-8"))["utterances"]
    if args.local_api:
        from fastapi.testclient import TestClient
        from backend.main import app
        from backend.routers.extraction import get_extractor

        if not args.use_configured_provider:
            app.dependency_overrides[get_extractor] = lambda: None
        predictions = {}
        with TestClient(app) as client:
            token = client.post("/api/v1/auth/login", json={
                "email": "asha.rural@example.demo", "password": "demo-rural-123",
            }).json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}
            for item in fixtures:
                programme = "newborn" if item["category"] == "ssbsk" else "ncd"
                reference = "SYN-NB-001" if programme == "newborn" else "SYN-NCD-002"
                response = client.post("/api/v1/extract", headers=headers, json={
                    "programme": programme, "patient_reference": reference, "utterance": item["utterance"],
                })
                predictions[item["id"]] = response.json() if response.is_success else {}
        app.dependency_overrides.pop(get_extractor, None)
    else:
        if args.predictions is None:
            parser.error("provide --predictions or use --local-api")
        predictions = json.loads(args.predictions.read_text(encoding="utf-8"))
    passed, total, failures = score(fixtures, predictions)
    accuracy = passed / total if total else 0.0
    print(f"Extraction evaluation: {passed}/{total} dimensions ({accuracy:.1%})")
    if failures:
        print("Failures:")
        print("\n".join(f"- {failure}" for failure in failures[:20]))
    if accuracy < GATE:
        print(f"FAIL: accuracy is below the {GATE:.0%} gate")
        return 1
    print(f"PASS: accuracy meets the {GATE:.0%} gate")
    return 0


if __name__ == "__main__":
    sys.exit(main())

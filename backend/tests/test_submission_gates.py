import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.main import app
from backend.mock_connectors import MockConnector, SimulationReceipt, SimulationStatus
from backend.schemas.draft_review import SubmissionResponse

# A001 in fixtures/households.json: assigned to demo_rural_1.
GOOD_IDENTITY = {"patient_name": "Baby of Anitha K.", "household_id": "H001"}

COMPLETE_NEWBORN_VISIT = {
    "weight": "2.8",
    "temperature": "36.8",
    "feeding_difficulty": "absent",
    "umbilical_cord_status": "normal",
    "skin_color_jaundice": "absent",
    "lethargy_or_convulsions": "absent",
    "date_of_visit": "2026-11-30",
}
CRITICAL = {"weight", "date_of_visit"}


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def login(client, persona):
    response = client.post("/api/v1/auth/login", json={
        "email": f"asha.{persona}@example.demo", "password": f"demo-{persona}-123",
    })
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def rural(client):
    return login(client, "rural")


def create_draft(client, values=None, patient="A001", worker="demo_rural_1", needs_confirmation=None):
    values = COMPLETE_NEWBORN_VISIT if values is None else values
    needs_confirmation = needs_confirmation or {}
    observations = [
        {
            "field": name,
            "value": value,
            "source": "spoken",
            "needs_confirmation": needs_confirmation.get(name, name in CRITICAL),
        }
        for name, value in values.items()
    ]
    response = client.post("/api/v1/drafts/review", json={
        "worker_id": worker,
        "patient_reference": patient,
        "programme": "ssbsk",
        "utterance_excerpt": "കുഞ്ഞിന്റെ ഭാരം 2.8 kg",
        "observations": observations,
    })
    assert response.status_code == 200
    return response.json()["draft_id"]


def confirm(client, draft_id, *fields, worker="demo_rural_1"):
    for field in fields:
        response = client.patch(f"/api/v1/drafts/{draft_id}/fields", json={
            "worker_id": worker, "field": field, "confirm": True,
        })
        assert response.status_code == 200


def submit(client, headers, draft_id, identifiers=GOOD_IDENTITY):
    return client.post(f"/api/v1/drafts/{draft_id}/submit", headers=headers,
                       json={"provided_identifiers": identifiers})


def failures(response):
    assert response.status_code == 422, response.text
    detail = response.json()["detail"]
    assert detail["error"] == "submission_blocked"
    return {(f["gate"], f["field"]) for f in detail["failures"]}


def test_confirmed_complete_visit_is_submitted_as_simulation_only(client, rural):
    draft_id = create_draft(client)
    confirm(client, draft_id, "weight", "date_of_visit")

    response = submit(client, rural, draft_id)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["simulation_only"] is True
    assert body["display_label"] == "SIMULATION ONLY: not sent to any government system."
    assert body["receipt"]["simulation_only"] is True
    assert body["receipt"]["message"].startswith("SIMULATION ONLY")
    assert body["receipt"]["connector"] == "mock_ssbsk_anm"
    assert body["submitted_by"] == "worker-rural-001"

    draft = client.get(f"/api/v1/drafts/{draft_id}").json()
    assert draft["submitted_at"] == body["submitted_at"]


def test_submitted_draft_is_locked(client, rural):
    draft_id = create_draft(client)
    confirm(client, draft_id, "weight", "date_of_visit")
    first = submit(client, rural, draft_id).json()

    again = submit(client, rural, draft_id)
    edit = client.patch(f"/api/v1/drafts/{draft_id}/fields", json={
        "worker_id": "demo_rural_1", "field": "weight", "value": "3.4",
    })

    assert again.status_code == 409
    assert again.json()["detail"]["receipt"]["request_id"] == first["receipt"]["request_id"]
    assert edit.status_code == 409
    assert edit.json()["detail"]["error"] == "draft_already_submitted"


def test_unconfirmed_critical_fields_block_submission(client, rural):
    draft_id = create_draft(client)
    confirm(client, draft_id, "date_of_visit")

    assert failures(submit(client, rural, draft_id)) == {("unconfirmed_field", "weight")}


def test_critical_field_needs_confirmed_at_even_when_not_flagged(client, rural):
    # A client can send needs_confirmation=false; confirmed_at is what counts (#31).
    draft_id = create_draft(client, needs_confirmation={"weight": False, "date_of_visit": False})

    assert failures(submit(client, rural, draft_id)) == {
        ("unconfirmed_field", "weight"),
        ("unconfirmed_field", "date_of_visit"),
    }


def test_editing_a_confirmed_critical_value_needs_reconfirmation(client, rural):
    draft_id = create_draft(client)
    confirm(client, draft_id, "weight", "date_of_visit")
    client.patch(f"/api/v1/drafts/{draft_id}/fields", json={
        "worker_id": "demo_rural_1", "field": "weight", "value": "2.4",
    })

    assert failures(submit(client, rural, draft_id)) == {("unconfirmed_field", "weight")}


def test_missing_invalid_and_not_assessed_fields_block_submission(client, rural):
    values = {**COMPLETE_NEWBORN_VISIT, "weight": "not_assessed", "feeding_difficulty": "maybe"}
    del values["temperature"]
    draft_id = create_draft(client, values)
    confirm(client, draft_id, "date_of_visit")

    assert failures(submit(client, rural, draft_id)) == {
        ("required_field_missing", "temperature"),
        ("not_assessed_not_allowed", "weight"),
        ("invalid_value", "feeding_difficulty"),
    }


@pytest.mark.parametrize("identifiers", [
    {},
    {"patient_name": "Baby of Anitha K."},                         # only one identifier
    {"patient_name": "Baby of Anitha K.", "household_id": "H004"},  # mismatch
])
def test_identity_must_be_verified_on_the_server(client, rural, identifiers):
    draft_id = create_draft(client)
    confirm(client, draft_id, "weight", "date_of_visit")

    assert failures(submit(client, rural, draft_id, identifiers)) == {("identity_not_verified", None)}


def test_all_failures_are_reported_together(client, rural):
    draft_id = create_draft(client, {"weight": "2.8"})

    blocked = failures(submit(client, rural, draft_id, {}))

    assert ("identity_not_verified", None) in blocked
    assert ("unconfirmed_field", "weight") in blocked
    assert ("required_field_missing", "date_of_visit") in blocked


def test_submission_requires_login(client):
    draft_id = create_draft(client)

    assert submit(client, {}, draft_id).status_code == 401


def test_workers_cannot_submit_each_others_drafts(client):
    draft_id = create_draft(client)
    confirm(client, draft_id, "weight", "date_of_visit")

    response = submit(client, login(client, "urban"), draft_id)

    assert response.status_code == 403
    assert response.json()["detail"]["error"] == "draft_not_owned"


def test_patient_outside_the_caseload_is_rejected(client, rural):
    # U001 belongs to the urban ASHA, even though this draft claims the rural one.
    draft_id = create_draft(client, patient="U001")
    confirm(client, draft_id, "weight", "date_of_visit")

    response = submit(client, rural, draft_id, {"patient_name": "x", "household_id": "y"})

    assert response.status_code == 403
    assert response.json()["detail"]["error"] == "cross_persona_access_denied"


def test_receipts_that_read_as_real_submissions_are_rejected():
    receipt = SimulationReceipt(
        connector=MockConnector.ssbsk_anm,
        status=SimulationStatus.delivered,
        request_id="sim-1",
        message="Submitted to SHAILI.",
    )

    with pytest.raises(ValidationError, match="SIMULATION ONLY"):
        SubmissionResponse(
            draft_id="drf-1", patient_reference="A001", programme="ssbsk",
            submitted_at="2026-11-30T00:00:00+00:00", submitted_by="worker-rural-001",
            receipt=receipt,
        )

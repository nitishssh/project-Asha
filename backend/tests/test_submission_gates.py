import pytest
from fastapi import HTTPException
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


def create_draft(client, headers, values=None, patient="A001", needs_confirmation=None):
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
    response = client.post("/api/v1/drafts/review", headers=headers, json={
        "patient_reference": patient,
        "programme": "ssbsk",
        "utterance_excerpt": "കുഞ്ഞിന്റെ ഭാരം 2.8 kg",
        "observations": observations,
    })
    assert response.status_code == 200
    return response.json()["draft_id"]


def confirm(client, headers, draft_id, *fields):
    for field in fields:
        response = client.patch(f"/api/v1/drafts/{draft_id}/fields", headers=headers, json={
            "field": field, "confirm": True,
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
    draft_id = create_draft(client, rural)
    confirm(client, rural, draft_id, "weight", "date_of_visit")

    response = submit(client, rural, draft_id)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["simulation_only"] is True
    assert body["display_label"] == "SIMULATION ONLY: not sent to any government system."
    assert body["receipt"]["simulation_only"] is True
    assert body["receipt"]["message"].startswith("SIMULATION ONLY")
    assert body["receipt"]["connector"] == "mock_ssbsk_anm"
    assert body["submitted_by"] == "worker-rural-001"

    draft = client.get(f"/api/v1/drafts/{draft_id}", headers=rural).json()
    assert draft["submitted_at"] == body["submitted_at"]


def test_submitted_draft_is_locked(client, rural):
    draft_id = create_draft(client, rural)
    confirm(client, rural, draft_id, "weight", "date_of_visit")
    first = submit(client, rural, draft_id).json()

    again = submit(client, rural, draft_id)
    edit = client.patch(f"/api/v1/drafts/{draft_id}/fields", headers=rural, json={
        "field": "weight", "value": "3.4",
    })

    assert again.status_code == 409
    assert again.json()["detail"]["receipt"]["request_id"] == first["receipt"]["request_id"]
    assert edit.status_code == 409
    assert edit.json()["detail"]["error"] == "draft_already_submitted"


def test_unconfirmed_critical_fields_block_submission(client, rural):
    draft_id = create_draft(client, rural)
    confirm(client, rural, draft_id, "date_of_visit")

    assert failures(submit(client, rural, draft_id)) == {("unconfirmed_field", "weight")}


def test_critical_field_needs_confirmed_at_even_when_not_flagged(client, rural):
    # A client can send needs_confirmation=false; confirmed_at is what counts (#31).
    draft_id = create_draft(client, rural, needs_confirmation={"weight": False, "date_of_visit": False})

    assert failures(submit(client, rural, draft_id)) == {
        ("unconfirmed_field", "weight"),
        ("unconfirmed_field", "date_of_visit"),
    }


def test_editing_a_confirmed_critical_value_needs_reconfirmation(client, rural):
    draft_id = create_draft(client, rural)
    confirm(client, rural, draft_id, "weight", "date_of_visit")
    client.patch(f"/api/v1/drafts/{draft_id}/fields", headers=rural, json={
        "field": "weight", "value": "2.4",
    })

    assert failures(submit(client, rural, draft_id)) == {("unconfirmed_field", "weight")}


def test_missing_invalid_and_not_assessed_fields_block_submission(client, rural):
    values = {**COMPLETE_NEWBORN_VISIT, "weight": "not_assessed", "feeding_difficulty": "maybe"}
    del values["temperature"]
    draft_id = create_draft(client, rural, values)
    confirm(client, rural, draft_id, "date_of_visit")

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
    draft_id = create_draft(client, rural)
    confirm(client, rural, draft_id, "weight", "date_of_visit")

    assert failures(submit(client, rural, draft_id, identifiers)) == {("identity_not_verified", None)}


def test_all_failures_are_reported_together(client, rural):
    draft_id = create_draft(client, rural, {"weight": "2.8"})

    blocked = failures(submit(client, rural, draft_id, {}))

    assert ("identity_not_verified", None) in blocked
    assert ("unconfirmed_field", "weight") in blocked
    assert ("required_field_missing", "date_of_visit") in blocked


def test_submission_requires_login(client, rural):
    draft_id = create_draft(client, rural)

    assert submit(client, {}, draft_id).status_code == 401


def test_workers_cannot_read_edit_or_submit_each_others_drafts(client, rural):
    draft_id = create_draft(client, rural)
    urban = login(client, "urban")

    responses = [
        client.get(f"/api/v1/drafts/{draft_id}", headers=urban),
        client.patch(f"/api/v1/drafts/{draft_id}/fields", headers=urban,
                     json={"field": "weight", "confirm": True}),
        submit(client, urban, draft_id),
    ]

    for response in responses:
        assert response.status_code == 403
        assert response.json()["detail"]["error"] == "draft_not_owned"


def test_draft_endpoints_require_login(client, rural):
    draft_id = create_draft(client, rural)

    assert client.post("/api/v1/drafts/review", json={
        "patient_reference": "A001", "programme": "ssbsk", "utterance_excerpt": "x",
    }).status_code == 401
    assert client.get(f"/api/v1/drafts/{draft_id}").status_code == 401
    assert client.patch(f"/api/v1/drafts/{draft_id}/fields",
                        json={"field": "weight", "confirm": True}).status_code == 401


def test_confirmation_is_recorded_against_the_logged_in_worker(client, rural):
    draft_id = create_draft(client, rural)
    # A worker_id in the body is ignored; the token decides who confirmed.
    client.patch(f"/api/v1/drafts/{draft_id}/fields", headers=rural, json={
        "worker_id": "demo_urban_1", "field": "weight", "confirm": True,
    })

    weight = next(f for f in client.get(f"/api/v1/drafts/{draft_id}", headers=rural).json()["fields"]
                  if f["field"] == "weight")
    assert weight["confirmed_by"] == "demo_rural_1"
    assert weight["confirmed_at"] is not None


@pytest.mark.parametrize("patient, programme, status, error", [
    ("U001", "ssbsk", 403, "cross_persona_access_denied"),  # the urban ASHA's patient
    ("A002", "ssbsk", 422, "programme_mismatch"),           # A002 is an NCD patient
])
def test_drafts_only_for_own_caseload_and_programme(client, rural, patient, programme, status, error):
    response = client.post("/api/v1/drafts/review", headers=rural, json={
        "patient_reference": patient, "programme": programme, "utterance_excerpt": "x",
    })

    assert response.status_code == status
    assert response.json()["detail"]["error"] == error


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


def test_changing_the_unit_of_a_confirmed_critical_field_needs_reconfirmation(client, rural):
    draft_id = create_draft(client, rural)
    confirm(client, rural, draft_id, "weight", "date_of_visit")
    response = client.patch(f"/api/v1/drafts/{draft_id}/fields", headers=rural, json={
        "field": "weight", "unit": "lb",
    })

    weight = next(f for f in response.json()["fields"] if f["field"] == "weight")
    assert weight["unit"] == "lb"
    assert weight["confirmed_at"] is None
    assert response.json()["edit_history"][-1]["new_unit"] == "lb"
    assert failures(submit(client, rural, draft_id)) == {("unconfirmed_field", "weight")}


@pytest.mark.parametrize("fragment", ["a", "an", "Kumari / Near"])
def test_ward_or_guardian_fragment_does_not_count_as_a_match(client, rural, fragment):
    draft_id = create_draft(client, rural)
    confirm(client, rural, draft_id, "weight", "date_of_visit")

    identifiers = {"patient_name": "Baby of Anitha K.", "ward_or_guardian": fragment}
    assert failures(submit(client, rural, draft_id, identifiers)) == {("identity_not_verified", None)}


@pytest.mark.parametrize("ward_or_guardian", ["Anitha Kumari", "near anganwadi 3", "Ward 3"])
def test_whole_guardian_landmark_or_ward_counts_as_a_match(client, rural, ward_or_guardian):
    draft_id = create_draft(client, rural)
    confirm(client, rural, draft_id, "weight", "date_of_visit")

    identifiers = {"patient_name": "Baby of Anitha K.", "ward_or_guardian": ward_or_guardian}
    assert submit(client, rural, draft_id, identifiers).status_code == 200


def test_concurrent_submits_produce_one_receipt(client, rural):
    from concurrent.futures import ThreadPoolExecutor

    draft_id = create_draft(client, rural)
    confirm(client, rural, draft_id, "weight", "date_of_visit")

    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = sorted(r.status_code for r in pool.map(lambda _: submit(client, rural, draft_id), range(8)))

    assert statuses == [200] + [409] * 7


def test_submission_refuses_a_draft_changed_after_the_gates_ran():
    from backend.schemas.draft_review import CreateDraftReviewRequest, EditDraftFieldRequest
    from backend.services.draft_review_service import DraftReviewService

    service = DraftReviewService()
    draft = service.create_draft(CreateDraftReviewRequest(
        patient_reference="A001", programme="ssbsk", utterance_excerpt="x",
        observations=[{"field": "weight", "value": "2.8"}],
    ), "demo_rural_1")
    checked = service.get_draft(draft.draft_id)
    service.edit_or_confirm_field(draft.draft_id, EditDraftFieldRequest(field="weight", value="9.9"), "demo_rural_1")

    with pytest.raises(HTTPException) as refused, service.locked(draft.draft_id):
        service.record_submission(SubmissionResponse(
            draft_id=draft.draft_id, patient_reference="A001", programme="ssbsk",
            submitted_at="2026-11-30T00:00:00+00:00", submitted_by="worker-rural-001",
            receipt=SimulationReceipt(
                connector=MockConnector.ssbsk_anm, status=SimulationStatus.delivered,
                request_id="sim-1", message="SIMULATION ONLY: test",
            ),
        ), checked)

    assert refused.value.status_code == 409
    assert refused.value.detail["error"] == "draft_changed_since_check"
    stored = service.get_draft(draft.draft_id)
    # The later edit is kept, and nothing was submitted.
    assert next(f for f in stored.fields if f.field == "weight").value == "9.9"
    assert stored.submitted_at is None
    assert service.get_submission(draft.draft_id) is None

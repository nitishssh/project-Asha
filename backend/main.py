import json
import os
import re
import sqlite3
import time
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from enum import Enum
from typing import Optional
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from backend.auth import JWT_EXPIRES_MINUTES, LoginRequest, TokenResponse, User, authenticate, current_user, issue_token, require_scope
from backend.mock_connectors import MockConnector, SimulationReceipt, SimulationStatus, simulate


class Programme(str, Enum):
    newborn = "newborn"
    ncd = "ncd"


class VisitStatus(str, Enum):
    draft = "draft"
    needs_review = "needs_review"
    confirmed = "confirmed"


class ReferralStatus(str, Enum):
    pending = "pending"
    sent = "sent"
    accepted = "accepted"
    rejected = "rejected"


class IntakeRequest(BaseModel):
    programme: Programme = Programme.newborn
    utterance: str = Field(min_length=1, max_length=2000)
    patient_reference: str


MAX_EXTRACT_CALLS_PER_SESSION = int(os.getenv("MAX_EXTRACT_CALLS_PER_SESSION", "50"))
MAX_EXTRACT_BODY_BYTES = int(os.getenv("MAX_UPLOAD_BYTES", "2000000"))
_extract_usage: dict[str, tuple[int, float]] = {}


class DraftRequest(BaseModel):
    programme: Programme
    patient_reference: str
    identity_confirmed: bool
    utterance: str = Field(min_length=1, max_length=2000)
    fields: dict = Field(default_factory=dict)


class ConfirmRequest(BaseModel):
    identity_confirmed: bool
    critical_fields_confirmed: bool


class FollowUpRequest(BaseModel):
    patient_reference: str
    due_date: str
    owner: str = "ASHA worker"
    action: str


class ReferralRequest(BaseModel):
    patient_reference: str
    reason: str
    destination: str
    simulation_outcome: SimulationStatus = SimulationStatus.pending


class ReferralStatusRequest(BaseModel):
    status: ReferralStatus


class NcdSimulationRequest(BaseModel):
    outcome: SimulationStatus = SimulationStatus.pending


class Patient(BaseModel):
    reference: str
    name: str
    age_or_stage: str
    programme: Programme
    village: str
    identifiers: list[str]


class Draft(BaseModel):
    id: str
    patient_reference: str
    programme: Programme
    status: VisitStatus
    identity_confirmed: bool
    critical_fields_confirmed: bool = False
    original_utterance: str
    fields: dict
    created_by: str
    updated_at: str


@asynccontextmanager
async def lifespan(_app: FastAPI):
    initialize_database()
    yield


app = FastAPI(title="ASHA Voice Copilot API", version="0.1.0", lifespan=lifespan)
allowed_origins = [origin.strip() for origin in os.getenv("ASHA_ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",") if origin.strip()]
if os.getenv("ASHA_DEMO_MODE", "true").lower() == "true":
    allowed_origins.append("null")
app.add_middleware(CORSMiddleware, allow_origins=sorted(set(allowed_origins)), allow_credentials=False, allow_methods=["GET", "POST", "OPTIONS"], allow_headers=["Authorization", "Content-Type"])

PATIENTS = {
    "SYN-NB-001": Patient(reference="SYN-NB-001", name="Demo Meera", age_or_stage="newborn · day 7", programme=Programme.newborn, village="Demo Ward", identifiers=["Family F-1001", "DOB 2026-11-22"]),
    "SYN-NCD-002": Patient(reference="SYN-NCD-002", name="Demo Lakshmi", age_or_stage="58 years", programme=Programme.ncd, village="Demo Ward", identifiers=["Family F-1002", "House H-204"]),
}
ASSIGNMENTS = {
    "worker-rural-001": ("SYN-NB-001", "SYN-NCD-002"),
    "worker-urban-001": ("SYN-NB-003", "SYN-NCD-004"),
}
for reference, original, name in (
    ("SYN-NB-003", "SYN-NB-001", "Demo Diya"),
    ("SYN-NCD-004", "SYN-NCD-002", "Demo Leela"),
):
    PATIENTS[reference] = PATIENTS[original].model_copy(update={
        "reference": reference, "name": name, "village": "Demo Urban Ward",
        "identifiers": [f"Family {reference}", f"House {reference[-3:]}"],
    })

DB_PATH = os.environ.get("ASHA_DB_PATH", Path(__file__).with_name("asha-demo.sqlite3"))
BP = re.compile(r"(?<![\w/])([1-9][0-9]{0,2})\s*/\s*([1-9][0-9]{0,2})\s*mm\s*hg\b", re.IGNORECASE)
WEIGHT = re.compile(r"(?<![\w.])([0-9]+(?:\.[0-9]+)?)\s*kg\b", re.IGNORECASE)


@contextmanager
def database():
    connection = sqlite3.connect(DB_PATH)
    try:
        with connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS records (
                    id TEXT PRIMARY KEY, worker TEXT NOT NULL,
                    kind TEXT NOT NULL, payload TEXT NOT NULL
                )
            """)
            connection.execute("CREATE INDEX IF NOT EXISTS idx_records_worker_kind ON records(worker, kind)")
            connection.execute("CREATE INDEX IF NOT EXISTS idx_records_kind_status ON records(kind, json_extract(payload, '$.status'))")
            yield connection
    finally:
        connection.close()


def insert_record(kind: str, item: dict) -> None:
    with database() as connection:
        connection.execute("INSERT INTO records VALUES (?, ?, ?, ?)",
                           (item["id"], item["created_by"], kind, json.dumps(item)))


def initialize_database() -> None:
    with database():
        pass


def assigned_patient(reference: str, user: User, programme: Programme | None = None) -> Patient:
    if reference not in ASSIGNMENTS.get(user.id, ()):
        raise HTTPException(status_code=404, detail="Assigned patient not found")
    result = PATIENTS[reference]
    if programme is not None and result.programme != programme:
        raise HTTPException(status_code=422, detail="Programme does not match assignment")
    return result


def missing_fields(programme: Programme, fields: dict) -> list[str]:
    name, pattern = ("weight", WEIGHT) if programme == Programme.newborn else ("bp", BP)
    measurement = fields.get(name)
    missing = []
    if not isinstance(measurement, str) or not pattern.fullmatch(measurement):
        missing.append(name)
    action = fields.get("next_action")
    if not isinstance(action, str) or not action.strip():
        missing.append("next_action")
    return missing


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def require(user: User, scope: str) -> User:
    return require_scope(user, scope)


def extract_fields(programme: Programme, utterance: str) -> tuple[dict, list[str]]:
    text = utterance.lower()
    if programme == Programme.newborn:
        weights = set(WEIGHT.findall(text))
        fields = {"weight": f"{next(iter(weights))} kg" if len(weights) == 1 else None,
                  "next_action": "follow-up" if "follow-up" in text else None}
    else:
        readings = set(BP.findall(text))
        reading = "/".join(next(iter(readings))) if len(readings) == 1 else None
        fields = {"bp": f"{reading} mmHg" if reading else None,
                  "next_action": "follow-up" if "follow-up" in text else None}
    return fields, missing_fields(programme, fields)


def sanitize_utterance(utterance: str) -> str:
    cleaned = re.sub(r"<[^>]+>", " ", utterance)
    cleaned = re.sub(r"(?i)\b(ignore|disregard)\s+(all\s+)?(previous|prior)\s+(instructions?|messages?)\b", " ", cleaned)
    cleaned = re.sub(r"(?i)\b(system|assistant|developer)\s*:\s*", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def enforce_extract_rate_limit(user: User) -> None:
    now_epoch = time.monotonic()
    count, window_start = _extract_usage.get(user.id, (0, now_epoch))
    if now_epoch - window_start >= 3600:
        count, window_start = 0, now_epoch
    if count >= MAX_EXTRACT_CALLS_PER_SESSION:
        raise HTTPException(status_code=429, detail={"error": "rate_limit", "fix": "wait before next extraction", "recovery": "retry_after_delay"})
    _extract_usage[user.id] = (count + 1, window_start)


@app.get("/api/v1/health")
def health() -> dict:
    return {"status": "ok", "product": "asha_voice_copilot", "simulation_only": True}


@app.post("/api/v1/auth/login", response_model=TokenResponse)
def login(request: LoginRequest) -> TokenResponse:
    user = authenticate(request.email, request.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password", headers={"WWW-Authenticate": "Bearer"})
    return TokenResponse(access_token=issue_token(user), expires_in=JWT_EXPIRES_MINUTES * 60, user=user)


@app.get("/api/v1/auth/me", response_model=User)
def me(user: User = Depends(current_user)) -> User:
    return require(user, "profile:read")


@app.get("/api/v1/day-plan")
def day_plan(user: User = Depends(current_user)) -> dict:
    require(user, "day_plan:read")
    items = []
    for reference in ASSIGNMENTS.get(user.id, ()):
        programme = PATIENTS[reference].programme
        newborn = programme == Programme.newborn
        items.append({"patient_reference": reference, "programme": programme,
                      "title": "Newborn home visit" if newborn else "Hypertension follow-up",
                      "due": "Today", "priority": "scheduled" if newborn else "follow-up"})
    return {"worker": user.name, "last_synced_at": now(), "cache_age": "just now",
            "simulation_only": True, "items": items}


@app.get("/api/v1/patients/{patient_reference}", response_model=Patient)
def patient(patient_reference: str, user: User = Depends(current_user)) -> Patient:
    require(user, "patient:read_assigned")
    return assigned_patient(patient_reference, user)


@app.post("/api/v1/extract")
def extract(request: IntakeRequest, raw_request: Request, user: User = Depends(current_user)) -> dict:
    require(user, "visit:draft")
    content_length = raw_request.headers.get("content-length")
    if content_length and int(content_length) > MAX_EXTRACT_BODY_BYTES:
        raise HTTPException(status_code=413, detail={"error": "audio_too_large", "fix": "request must be under the configured size limit", "recovery": "retry_with_smaller_request"})
    enforce_extract_rate_limit(user)
    assigned_patient(request.patient_reference, user, request.programme)
    utterance = sanitize_utterance(request.utterance)
    fields, missing = extract_fields(request.programme, utterance)
    return {"schema_version": "1.0", "programme": request.programme, "patient_reference": request.patient_reference, "fields": fields, "missing_required_fields": missing, "needs_confirmation": [key for key, value in fields.items() if value is not None], "original_utterance": utterance, "simulation_only": True}


@app.post("/api/v1/visits/draft", response_model=Draft)
def save_draft(request: DraftRequest, user: User = Depends(current_user)) -> Draft:
    require(user, "visit:draft")
    assigned_patient(request.patient_reference, user, request.programme)
    if not request.identity_confirmed:
        raise HTTPException(status_code=400, detail="Patient identity must be confirmed")
    draft = Draft(id=str(uuid4()), patient_reference=request.patient_reference, programme=request.programme, status=VisitStatus.needs_review if missing_fields(request.programme, request.fields) else VisitStatus.draft, identity_confirmed=True, original_utterance=request.utterance, fields=request.fields, created_by=user.id, updated_at=now())
    insert_record("draft", draft.model_dump(mode="json"))
    return draft


@app.post("/api/v1/visits/{draft_id}/confirm", response_model=Draft)
def confirm_draft(draft_id: str, request: ConfirmRequest, user: User = Depends(current_user)) -> Draft:
    require(user, "visit:confirm")
    with database() as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT payload FROM records WHERE id = ? AND worker = ? AND kind = 'draft'",
            (draft_id, user.id),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Draft not found")
        draft = Draft.model_validate_json(row[0])
        assigned_patient(draft.patient_reference, user, draft.programme)
        if not draft.identity_confirmed or not request.identity_confirmed or not request.critical_fields_confirmed:
            raise HTTPException(status_code=400, detail="Identity and critical fields must be confirmed")
        missing = missing_fields(draft.programme, draft.fields)
        if missing:
            raise HTTPException(status_code=422, detail="Missing or invalid fields: " + ", ".join(missing))
        if draft.status != VisitStatus.confirmed:
            draft.status = VisitStatus.confirmed
            draft.critical_fields_confirmed = True
            draft.updated_at = now()
            updated = connection.execute(
                "UPDATE records SET payload = ? WHERE id = ? AND worker = ? AND kind = 'draft'",
                (draft.model_dump_json(), draft_id, user.id),
            )
            if updated.rowcount != 1:
                raise HTTPException(status_code=409, detail="Draft changed or is no longer owned by this worker")
    return draft


@app.post("/api/v1/follow-ups")
def create_follow_up(request: FollowUpRequest, user: User = Depends(current_user)) -> dict:
    require(user, "follow_up:create")
    assigned_patient(request.patient_reference, user)
    item = {"id": str(uuid4()), **request.model_dump(), "status": "open", "created_by": user.id, "simulation_only": True}
    insert_record("follow_up", item)
    return item


@app.post("/api/v1/referrals/simulate-send")
def simulate_referral(request: ReferralRequest, user: User = Depends(current_user)) -> dict:
    require(user, "referral:create")
    assigned_patient(request.patient_reference, user)
    receipt = simulate(MockConnector.ssbsk_anm, request.simulation_outcome).model_dump(mode="json")
    item = {"id": str(uuid4()), **request.model_dump(exclude={"simulation_outcome"}),
            "created_by": user.id, "status": ReferralStatus.pending.value, "updated_at": now(), "simulation_only": True,
            "message": receipt["message"], "receipt": receipt}
    insert_record("referral", item)
    return item


@app.get("/api/v1/referrals")
def list_referrals(user: User = Depends(current_user)) -> dict:
    require(user, "referral:create")
    with database() as connection:
        rows = connection.execute(
            "SELECT payload FROM records WHERE worker = ? AND kind = 'referral' ORDER BY rowid DESC",
            (user.id,),
        ).fetchall()
    return {"items": [json.loads(row[0]) for row in rows], "simulation_only": True}


@app.get("/api/v1/referrals/{referral_id}")
def get_referral(referral_id: str, user: User = Depends(current_user)) -> dict:
    require(user, "referral:create")
    with database() as connection:
        row = connection.execute(
            "SELECT payload FROM records WHERE id = ? AND worker = ? AND kind = 'referral'",
            (referral_id, user.id),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Referral not found")
    return json.loads(row[0])


@app.patch("/api/v1/referrals/{referral_id}/status")
def update_referral_status(referral_id: str, request: ReferralStatusRequest, user: User = Depends(current_user)) -> dict:
    require(user, "referral:create")
    allowed = {
        ReferralStatus.pending: {ReferralStatus.sent, ReferralStatus.rejected},
        ReferralStatus.sent: {ReferralStatus.accepted, ReferralStatus.rejected},
        ReferralStatus.accepted: set(),
        ReferralStatus.rejected: set(),
    }
    with database() as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT payload FROM records WHERE id = ? AND worker = ? AND kind = 'referral'",
            (referral_id, user.id),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Referral not found")
        item = json.loads(row[0])
        current = ReferralStatus(item["status"])
        if request.status not in allowed[current]:
            raise HTTPException(status_code=409, detail=f"Invalid referral transition: {current} -> {request.status}")
        item["status"] = request.status.value
        item["updated_at"] = now()
        updated = connection.execute(
            "UPDATE records SET payload = ? WHERE id = ? AND worker = ? AND kind = 'referral'",
            (json.dumps(item), referral_id, user.id),
        )
        if updated.rowcount != 1:
            raise HTTPException(status_code=409, detail="Referral changed or is no longer owned by this worker")
    return item


@app.post("/api/v1/visits/{draft_id}/simulate-ncd-sync", response_model=SimulationReceipt)
def simulate_ncd_sync(
    draft_id: str, request: NcdSimulationRequest, user: User = Depends(current_user)
) -> SimulationReceipt:
    require(user, "visit:confirm")
    with database() as connection:
        row = connection.execute(
            "SELECT payload FROM records WHERE id = ? AND worker = ? AND kind = 'draft'",
            (draft_id, user.id),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Draft not found")
    draft = Draft.model_validate_json(row[0])
    assigned_patient(draft.patient_reference, user, draft.programme)
    if draft.programme != Programme.ncd or draft.status != VisitStatus.confirmed:
        raise HTTPException(status_code=409, detail="A confirmed NCD visit is required")
    receipt = simulate(MockConnector.shaili_ncd, request.outcome)
    insert_record("ncd_sync", {
        "id": receipt.request_id, "created_by": user.id,
        "visit_id": draft_id, "receipt": receipt.model_dump(mode="json"),
    })
    return receipt


@app.get("/api/v1/day-summary")
def day_summary(user: User = Depends(current_user)) -> dict:
    require(user, "day_plan:read")
    with database() as connection:
        records = [(kind, json.loads(payload)) for kind, payload in connection.execute(
            "SELECT kind, payload FROM records WHERE worker = ?", (user.id,))]
    return {
        "completed_visits": sum(kind == "draft" and item["status"] == "confirmed" for kind, item in records),
        "drafts_needing_review": sum(kind == "draft" and item["status"] != "confirmed" for kind, item in records),
        "open_follow_ups": sum(kind == "follow_up" and item["status"] == "open" for kind, item in records),
        "simulation_referrals": sum(kind == "referral" for kind, _ in records),
        "simulation_only": True,
    }

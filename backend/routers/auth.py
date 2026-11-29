from fastapi import APIRouter, Depends

from ..assignments import Assignment, assigned_patient
from ..auth import LoginRequest, TokenResponse, Worker, current_worker, login, require_scope


router = APIRouter(tags=["worker"])


@router.post("/auth/login", response_model=TokenResponse)
def login_worker(request: LoginRequest) -> TokenResponse:
    return login(request)


@router.get("/auth/me", response_model=Worker)
def read_worker(worker: Worker = Depends(current_worker)) -> Worker:
    require_scope(worker, "profile:read")
    return worker


@router.get("/patients/{reference}", response_model=Assignment)
def read_assignment(reference: str, worker: Worker = Depends(current_worker)) -> Assignment:
    require_scope(worker, "patient:read_assigned")
    return assigned_patient(reference, worker)

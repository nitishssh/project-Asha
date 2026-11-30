"""JWT authentication for synthetic ASHA workers."""

import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field


class Worker(BaseModel):
    id: str
    email: str
    name: str
    role: str = "asha_worker"
    persona: str
    scopes: tuple[str, ...] = (
        "profile:read", "patient:read_assigned", "visit:draft", "referral:create",
    )


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: Worker


WORKERS = {
    f"asha.{persona}@example.demo": Worker(
        id=f"worker-{persona}-001", email=f"asha.{persona}@example.demo",
        name=f"Demo {persona.title()} ASHA", persona=persona,
    )
    for persona in ("rural", "urban")
}
# Synthetic ANM/CHO who reviews referrals in the simulated inbox.
WORKERS["anm.demo@example.demo"] = Worker(
    id="worker-anm-001", email="anm.demo@example.demo", name="Demo ANM",
    role="anm", persona="anm", scopes=("profile:read", "referral:review"),
)
ISSUER = "asha-voice-copilot"
AUDIENCE = "asha-api"
TOKEN_SECONDS = 1800
SIGNING_KEY = os.getenv("ASHA_JWT_SECRET") or secrets.token_hex(32)
if len(SIGNING_KEY.encode()) < 32:
    raise RuntimeError("ASHA_JWT_SECRET must contain at least 32 bytes")
BEARER = HTTPBearer(auto_error=False)


def unauthorized() -> HTTPException:
    return HTTPException(401, "Invalid credentials or access token",
                         headers={"WWW-Authenticate": "Bearer"})


def login(request: LoginRequest) -> TokenResponse:
    worker = WORKERS.get(request.email.strip().lower())
    expected = f"demo-{worker.persona}-123" if worker else "invalid-demo-account"
    if not hmac.compare_digest(expected.encode(), request.password.encode()) or worker is None:
        raise unauthorized()
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {"sub": worker.id, "iss": ISSUER, "aud": AUDIENCE, "iat": now,
         "exp": now + timedelta(seconds=TOKEN_SECONDS)},
        SIGNING_KEY, algorithm="HS256",
    )
    return TokenResponse(access_token=token, expires_in=TOKEN_SECONDS, user=worker)


def current_worker(credentials: HTTPAuthorizationCredentials | None = Depends(BEARER)) -> Worker:
    if credentials is None:
        raise unauthorized()
    try:
        claims = jwt.decode(credentials.credentials, SIGNING_KEY, algorithms=["HS256"],
                            issuer=ISSUER, audience=AUDIENCE,
                            options={"require": ["sub", "iss", "aud", "iat", "exp"]})
    except jwt.InvalidTokenError:
        raise unauthorized() from None
    worker = next((worker for worker in WORKERS.values() if worker.id == claims["sub"]), None)
    if worker is None:
        raise unauthorized()
    return worker


def persona_id(worker: Worker) -> str:
    """The demo persona id a worker acts as (households.json assigned_to, referral recipients)."""
    return f"demo_{worker.persona}_1"


def require_scope(worker: Worker, scope: str) -> None:
    if scope not in worker.scopes:
        raise HTTPException(403, "Insufficient scope")

from typing import Literal
from pydantic import BaseModel


class DemoPersona(BaseModel):
    persona_id: str
    display_name: str
    role: Literal["asha", "anm", "supervisor"]
    setting: Literal["rural", "urban", "facility", "cluster"]
    area_label: str
    assigned_household_count: int
    primary_patient_ref: str | None = None
    is_demo: Literal[True] = True
    demo_disclaimer: str = "DEMO ONLY — Synthetic accounts · No real sign-up or patient access"


class PersonaListResponse(BaseModel):
    simulation_only: Literal[True] = True
    max_taps_to_voice_capture: Literal[2] = 2
    personas: list[DemoPersona]


class PersonaSelectResponse(BaseModel):
    simulation_only: Literal[True] = True
    persona: DemoPersona
    primary_patient_ref: str | None = None
    primary_visit_id: str | None = None
    taps_used: int
    taps_to_voice_capture: int

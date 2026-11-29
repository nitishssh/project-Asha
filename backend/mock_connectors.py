from enum import Enum
from uuid import uuid4

from pydantic import BaseModel
from typing import Literal


class MockConnector(str, Enum):
    shaili_ncd = "mock_shaili_ncd"
    ssbsk_anm = "mock_ssbsk_anm"


class SimulationStatus(str, Enum):
    pending = "simulation_pending"
    delivered = "simulation_delivered"
    failed = "simulation_failed"


class SimulationReceipt(BaseModel):
    connector: MockConnector
    simulation_only: Literal[True] = True
    status: SimulationStatus
    request_id: str
    message: str


def simulate(connector: MockConnector, outcome: SimulationStatus) -> SimulationReceipt:
    messages = {
        SimulationStatus.pending: "The request is pending in the simulator.",
        SimulationStatus.delivered: "The simulator processed the request.",
        SimulationStatus.failed: "The simulator could not process the request.",
    }
    return SimulationReceipt(
        connector=connector,
        status=outcome,
        request_id=f"sim-{uuid4()}",
        message=f"SIMULATION ONLY: {messages[outcome]}",
    )

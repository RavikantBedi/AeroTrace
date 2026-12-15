"""Synthetic regression fixtures and read-only import of SITL measurements."""

import hashlib
from typing import Literal, Protocol

from fastapi import APIRouter
from pydantic import Field
from sqlalchemy import select, text

from aerotrace_shared.errors import BadRequestError

from .store import Actor, Data, Input, Record, Text, db, record

router = APIRouter()


class Scenario(Input):
    name: Text
    model: Text
    firmware: Text
    mission: Text
    version: Text
    mode: Literal["MOCK", "SITL_IMPORT"]
    expected_max: float = Field(gt=0)
    measurements: list[float] = Field(default_factory=list, max_length=10000)


class SimulatorAdapter(Protocol):
    def error(self, scenario: Scenario) -> float: ...


class MockSimulatorAdapter:
    def error(self, scenario: Scenario) -> float:
        identity = "|".join((scenario.model, scenario.mission, scenario.version, scenario.firmware))
        seed = hashlib.sha256(identity.encode()).digest()
        return round(int.from_bytes(seed[:2]) / 65535 * 10, 3)


class SITLAdapter:
    def error(self, scenario: Scenario) -> float:
        if not scenario.measurements:
            raise BadRequestError("Import recorded SITL position errors in metres")
        return max(abs(x) for x in scenario.measurements)


@router.post("/simulator", status_code=201)
async def simulate(body: Scenario, actor: Actor) -> Data:
    adapter: SimulatorAdapter = MockSimulatorAdapter() if body.mode == "MOCK" else SITLAdapter()
    actual = adapter.error(body)
    group = body.model_dump_json(exclude={"firmware", "measurements", "expected_max"})
    key = hashlib.sha256(group.encode()).hexdigest()
    simulator = db("simulator")
    async with simulator.write() as session:
        await session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:id))"), {"id": key})
        previous = await session.scalar(
            select(Record).where(Record.parent == key).order_by(Record.created_at.desc()).limit(1)
        )
        baseline = previous.data["actual"] if previous else None
        regression = baseline is not None and actual > baseline
        data = {
            **body.model_dump(exclude={"measurements"}),
            "actual": actual,
            "baseline": baseline,
            "previous": previous.id if previous else None,
            "regression": regression,
        }
        row = record("simulation", data, "PASS" if actual <= body.expected_max else "FAIL", key)
        action = "regression.detected" if regression else "run.completed"
        return await simulator.save(session, row, action, actor.sub)

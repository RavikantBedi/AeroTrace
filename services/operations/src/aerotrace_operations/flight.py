"""Test evidence and point-in-time flight configuration."""

import asyncio
import hashlib
import json
from typing import Any, Literal
from uuid import UUID

import httpx
from fastapi import APIRouter, Request
from pydantic import Field

from aerotrace_shared.db import utcnow
from aerotrace_shared.errors import BadRequestError, ConflictError, UpstreamUnavailableError

from .acceptance import TelemetryCriteria, approved_coverage
from .store import Actor, Data, Input, Text, db, fetch, record, settings

router = APIRouter()


@router.get("/flights/{flight_id}")
async def read_flight(flight_id: UUID) -> Data:
    return await db("flight").get("flight", str(flight_id))


class Campaign(Input):
    name: Text
    objective: Text


class Plan(Input):
    campaign_id: UUID
    name: Text


class Case(Input):
    plan_id: UUID
    name: Text
    criteria: Text
    telemetry_criteria: TelemetryCriteria | None = None


class Run(Input):
    case_id: UUID
    flight_id: UUID
    result: Literal["PASS", "FAIL", "WAIVER"]
    evidence: Text


class Approval(Input):
    reason: Text


class Waypoint(Input):
    seconds: float = Field(ge=0)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    altitude: float


class Flight(Input):
    name: Text
    campaign_id: UUID
    snapshot_id: UUID
    operator: Text
    mission: Text
    waypoints: list[Waypoint] = Field(default_factory=list, max_length=500)


class Checklist(Input):
    phase: Literal["PRE", "POST"]
    items: list[Text] = Field(min_length=1, max_length=50)


async def reference(request: Request, service: str, path: str) -> Any:
    base = settings.vehicle_service_url if service == "vehicle" else settings.inventory_service_url
    try:
        response = await request.app.state.http.get(
            f"{base}/api/v1/{path}", headers={"Authorization": request.headers["authorization"]}
        )
    except httpx.HTTPError as exc:
        raise UpstreamUnavailableError("Reference unavailable") from exc
    if response.status_code != 200:
        raise BadRequestError("Referenced resource is missing or inaccessible")
    return response.json()


@router.post("/test-campaigns", status_code=201)
async def campaign(body: Campaign, actor: Actor) -> Data:
    return await db("test").create(record("campaign", body.model_dump(), key=body.name), "campaign.created", actor.sub)


@router.post("/test-campaigns/plans", status_code=201)
async def plan(body: Plan, actor: Actor) -> Data:
    parent = str(body.campaign_id)
    await db("test").get("campaign", parent)
    return await db("test").create(
        record("plan", body.model_dump(mode="json"), parent=parent), "plan.created", actor.sub
    )


@router.post("/test-campaigns/cases", status_code=201)
async def case(body: Case, actor: Actor) -> Data:
    parent = str(body.plan_id)
    plan = await db("test").get("plan", parent)
    data = {**body.model_dump(mode="json"), "campaign_id": plan["campaign_id"]}
    return await db("test").create(record("case", data, parent=parent), "case.created", actor.sub)


@router.post("/test-campaigns/runs", status_code=201)
async def run(body: Run, actor: Actor) -> Data:
    case = await db("test").get("case", str(body.case_id))
    flight = await db("flight").get("flight", str(body.flight_id))
    if case["campaign_id"] != flight["campaign_id"]:
        raise BadRequestError("Case and flight must belong to the same campaign")
    data = {
        **body.model_dump(mode="json"),
        "case_revision": case["revision"],
        "telemetry_criteria": case.get("telemetry_criteria"),
    }
    row = record("run", data, "PENDING", flight["id"])
    return await db("test").create(row, "run.completed", actor.sub)


@router.post("/test-campaigns/runs/{run_id}/approve")
async def approve(run_id: UUID, body: Approval, actor: Actor) -> Data:
    tests = db("test")
    async with tests.write() as session:
        row = await fetch(session, "run", str(run_id), True)
        if row.state != "PENDING":
            raise ConflictError("Run already reviewed")
        if row.actor == actor.sub:
            raise ConflictError("A different user must approve the test run")
        data = {**row.data, "review": body.reason, "submitted_by": row.actor, "reviewed_at": utcnow().isoformat()}
        if data.get("telemetry_criteria"):
            flight = await read_flight(UUID(data["flight_id"]))
            criteria = TelemetryCriteria.model_validate(data["telemetry_criteria"])
            if criteria.limits or data["result"] == "PASS":
                acceptance = await approved_coverage(data, flight, criteria)
                measured = acceptance["measured_outcome"]["status"]
                if data["result"] != "WAIVER" and measured not in {"COVERAGE_ONLY", data["result"]}:
                    raise BadRequestError(f"Submitted {data['result']} conflicts with measured {measured}")
                data["telemetry_acceptance"] = acceptance
        row.data = data
        row.state = "APPROVED"
        return await tests.save(session, row, "run.approved", actor.sub)


@router.post("/flights", status_code=201)
async def flight(body: Flight, request: Request, actor: Actor) -> Data:
    if any(a.seconds >= b.seconds for a, b in zip(body.waypoints, body.waypoints[1:], strict=False)):
        raise BadRequestError("Planned times must increase")
    campaign = await db("test").get("campaign", str(body.campaign_id))
    snapshot = await reference(request, "vehicle", f"configuration-snapshots/{body.snapshot_id}")
    vehicle_id = snapshot["vehicle_id"]
    vehicle, parts = await asyncio.gather(
        reference(request, "vehicle", f"vehicles/{vehicle_id}"),
        reference(request, "inventory", f"inventory/vehicles/{vehicle_id}/parts"),
    )
    data = {
        **body.model_dump(mode="json"),
        "vehicle_id": vehicle_id,
        "vehicle": vehicle["serial_number"],
        "firmware": snapshot["firmware_version"],
        "snapshot_hash": snapshot["snapshot_hash"],
        "bom_id": snapshot["bom_revision_id"],
        "campaign": campaign["name"],
        "parts": parts,
        "checks": {},
    }
    return await db("flight").create(record("flight", data, "PLANNED", vehicle_id, body.name), "created", actor.sub)


@router.post("/flights/{flight_id}/checklist")
async def checklist(flight_id: UUID, body: Checklist, request: Request, actor: Actor) -> Data:
    flights = db("flight")
    async with flights.write() as session:
        row = await fetch(session, "flight", str(flight_id), True)
        expected = "PLANNED" if body.phase == "PRE" else "PRE_RECORDED"
        if row.state != expected:
            raise ConflictError("Record each checklist once, in order")
        entry = {"items": body.items, "actor": actor.sub, "at": utcnow().isoformat()}
        data = {**row.data, "checks": {**row.data["checks"], body.phase: entry}}
        if body.phase == "PRE":
            parts: list[Data] = await reference(
                request, "inventory", f"inventory/vehicles/{data['vehicle_id']}/parts"
            )
            planned_ids = {part["installation_id"] for part in data["parts"]}
            if {part["installation_id"] for part in parts} != planned_ids:
                raise ConflictError(
                    "Installed parts changed after planning. Create a flight with the current installation."
                )
            manifest = {
                "vehicle_id": data["vehicle_id"],
                "snapshot_id": data["snapshot_id"],
                "snapshot_hash": data["snapshot_hash"],
                "bom_id": data["bom_id"],
                "captured_at": utcnow().isoformat(),
                "parts": sorted(parts, key=lambda part: part["installation_id"]),
            }
            data["as_tested_manifest"] = manifest
            data["as_tested_sha256"] = hashlib.sha256(
                json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest()
        elif (captured := data.get("as_tested_manifest")) is not None:
            current: list[Data] = await reference(
                request, "inventory", f"inventory/vehicles/{data['vehicle_id']}/parts"
            )
            if {p["installation_id"] for p in current} != {p["installation_id"] for p in captured["parts"]}:
                raise ConflictError("Installed parts changed after PRE. Record a new flight and PRE checklist.")
        row.data = data
        row.state = "PRE_RECORDED" if body.phase == "PRE" else "COMPLETE"
        return await flights.save(session, row, "checklist.recorded", actor.sub)

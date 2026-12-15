"""Reconcile released requirements with issued serials and installed parts."""

from collections import Counter
from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import Field
from sqlalchemy import cast, select
from sqlalchemy.dialects.postgresql import JSONB

from aerotrace_shared.db import utcnow
from aerotrace_shared.errors import BadRequestError, ConflictError

from .flight import reference
from .store import Actor, Data, Input, Record, Text, db, fetch, record

router = APIRouter()


class Order(Input):
    name: Text
    vehicle_id: UUID
    bom_id: UUID
    issued: list[Text] = Field(min_length=1, max_length=1000)
    due: date
    work_order: Text


class Check(Input):
    revision: int
    result: Literal["QC", "DEFECT", "REWORK", "SCRAP", "READY"]
    evidence: Text
    issued: list[Text] | None = Field(default=None, min_length=1, max_length=1000)


class Inspection(Input):
    part_id: UUID
    action: Literal["INSPECTION", "MAINTENANCE", "FAILURE"]
    evidence: Text
    hours_limit: float = Field(gt=0)
    cycles_limit: int = Field(gt=0)


def reconcile(lines: list[Data], issued: list[str], installed: list[Data], wrong_revision: bool) -> Data:
    planned: Counter[str] = Counter()
    for line in lines:
        planned[line["part_number"]] += line["quantity"]
    actual = Counter(p["part_number"] for p in installed)
    serials = Counter(p["serial_number"] for p in installed)
    issued_counts = Counter(issued)
    return {
        "missing": dict(planned - actual),
        "unexpected": dict(actual - planned),
        "duplicate": [s for s, n in issued_counts.items() if n > 1],
        "serial_missing": list((issued_counts - serials).elements()),
        "serial_unissued": list((serials - issued_counts).elements()),
        "wrong_revision": wrong_revision,
    }


async def capture(request: Request, data: Data) -> Data:
    vehicle = UUID(data["vehicle_id"])
    bom = await reference(request, "inventory", f"boms/{UUID(data['bom_id'])}")
    await reference(request, "vehicle", f"vehicles/{vehicle}")
    if bom["status"] != "RELEASED":
        raise BadRequestError("Order requires a released BOM")
    snapshots = await reference(request, "vehicle", f"vehicles/{vehicle}/configuration-snapshots")
    latest: Data = max(snapshots, key=lambda s: s["created_at"], default={})
    parts = await reference(request, "inventory", f"inventory/vehicles/{vehicle}/parts")
    differences = reconcile(bom["lines"], data["issued"], parts, latest.get("bom_revision_id") != data["bom_id"])
    return {
        **data,
        "parts": parts,
        "planned": bom["lines"],
        "differences": differences,
        "balanced": not any(differences.values()),
    }


@router.post("/production", status_code=201)
async def order(body: Order, request: Request, actor: Actor) -> Data:
    data = await capture(request, body.model_dump(mode="json"))
    data["history"] = []
    return await db("production").create(
        record("order", data, "ISSUED", str(body.vehicle_id), body.name), "order.created", actor.sub
    )


@router.post("/production/{key}/check")
async def check(key: UUID, body: Check, request: Request, actor: Actor) -> Data:
    production = db("production")
    data = await production.get("order", str(key))
    if body.issued:
        data["issued"] = body.issued
    updated = await capture(request, data)
    async with production.write() as session:
        row = await fetch(session, "order", str(key), True)
        if row.state in {"SCRAP", "READY"} or row.revision != body.revision or data["revision"] != body.revision:
            raise ConflictError("Order closed or revised")
        if body.result == "READY" and (not updated["balanced"] or row.state != "QC" or body.issued):
            raise ConflictError("Reconcile and record QC before readiness")
        if row.state == "DEFECT" and body.result not in {"REWORK", "SCRAP"}:
            raise ConflictError("Disposition required")
        entry = {
            "by": actor.sub,
            "at": utcnow().isoformat(),
            "result": body.result,
            "evidence": body.evidence,
            "differences": updated["differences"],
            "issued": updated["issued"],
        }
        row.data = {
            **row.data,
            **{k: updated[k] for k in ("parts", "issued", "differences", "balanced")},
            "history": [*row.data["history"], entry],
        }
        row.state = body.result
        return await production.save(session, row, "order.updated", actor.sub)


@router.post("/production/inspections", status_code=201)
async def inspect(body: Inspection, request: Request, actor: Actor) -> Data:
    await reference(request, "inventory", f"parts/{body.part_id}")
    item = record("inspection", body.model_dump(mode="json"), body.action, str(body.part_id))
    return await db("production").create(item, "inspection.recorded", actor.sub)


@router.get("/production/lots/{lot_id}")
async def lots(lot_id: UUID) -> list[Data]:
    async with db("production").sessions() as session:
        rows = await session.scalars(select(Record).where(
            Record.kind == "order", cast(Record.data, JSONB).contains({"parts": [{"lot_id": str(lot_id)}]})
        ))
        return [row.view() for row in rows]


@router.get("/production/parts/{part_id}")
async def usage(part_id: UUID, request: Request) -> Data:
    history = await reference(request, "inventory", f"inventory/parts/{part_id}/genealogy")
    async with db("flight").sessions() as session:
        rows = await session.scalars(select(Record).where(
            Record.kind == "flight", Record.state == "COMPLETE",
            cast(Record.data, JSONB).contains({"parts": [{"part_id": str(part_id)}]}),
        ))
        flights = [row.view() for row in rows]
    async with db("analytics").sessions() as session:
        results = await session.scalars(
            select(Record).where(Record.kind == "analysis", Record.parent.in_([f["id"] for f in flights]))
        )
        durations: dict[str, float] = {}
        for result in results:
            fid = result.data["flight_id"]
            durations[fid] = max(durations.get(fid, 0), result.data["metrics"]["duration"])
    hours = sum(durations.values()) / 3600
    inspections = await db("production").list("inspection", str(part_id))
    review = bool(
        inspections and (hours >= inspections[0]["hours_limit"] or len(flights) >= inspections[0]["cycles_limit"])
    )
    return {
        "flights": flights,
        "cycles": len(flights),
        "hours": hours,
        "unmeasured": len(flights) - len(durations),
        "review": review,
        "inspections": inspections,
        "installations": history,
    }

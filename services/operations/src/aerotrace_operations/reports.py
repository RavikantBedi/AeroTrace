"""Queued PDF evidence packs with bounded retries."""

import asyncio
import json
from datetime import UTC, datetime
from time import monotonic
from uuid import UUID

from fastapi import APIRouter, Response
from prometheus_client import Histogram
from sqlalchemy.ext.asyncio import AsyncSession

from aerotrace_shared.errors import ConflictError

from . import storage
from .report_document import render
from .store import Actor, Data, Input, Record, db, record, settings

router = APIRouter()
GENERATION = Histogram("aerotrace_pdf_seconds", "Time to assemble and store a report")


class RequestReport(Input):
    analysis_id: UUID


@router.post("/reports", status_code=202)
async def request_report(body: RequestReport, actor: Actor) -> Data:
    analysis = await db("analytics").get("analysis", str(body.analysis_id))
    data = {"analysis_id": analysis["id"], "flight_id": analysis["flight_id"]}
    return await db("report").create(record("report", data, "QUEUED", analysis["flight_id"]), "requested", actor.sub)


@router.get("/reports/{key}/pdf")
async def download(key: UUID) -> Response:
    report = await db("report").get("report", str(key))
    if report["state"] != "READY":
        raise ConflictError("Report is not ready")
    pdf = await asyncio.to_thread(storage.read, settings.minio_bucket_reports, report["sha256"])
    return Response(
        pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="AeroTrace-flight-evidence-{key}.pdf"'},
    )


@router.get("/reports/{key}/inputs")
async def download_inputs(key: UUID) -> Response:
    report = await db("report").get("report", str(key))
    if report["state"] != "READY" or not report.get("inputs_sha256"):
        raise ConflictError("Frozen inputs are unavailable. Generate a new evidence pack.")
    digest = report["inputs_sha256"]
    bundle = await asyncio.to_thread(storage.read, settings.minio_bucket_reports, digest)
    return Response(
        bundle,
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="AeroTrace-inputs-{key}.json"',
            "X-Evidence-SHA256": digest,
        },
    )


async def generate(session: AsyncSession, row: Record) -> None:
    start = monotonic()
    flight_id = row.data["flight_id"]
    flight, analysis, issues, runs = await asyncio.gather(
        db("flight").get("flight", flight_id),
        db("analytics").get("analysis", row.data["analysis_id"]),
        db("issue").list("issue", flight_id, limit=None),
        db("test").list("run", flight_id, limit=None),
    )
    generated_at = datetime.now(UTC).isoformat()
    metadata = {"id": row.id, "generated_at": generated_at, "requested_at": row.created_at.isoformat()}
    inputs = {"flight": flight, "analysis": analysis, "issues": issues, "runs": runs, "report": metadata}
    inputs_key = await asyncio.to_thread(
        storage.put, settings.minio_bucket_reports, json.dumps(inputs, sort_keys=True).encode()
    )
    pdf = await asyncio.to_thread(
        render,
        flight,
        analysis,
        issues,
        runs,
        metadata,
    )
    key = await asyncio.to_thread(storage.put, settings.minio_bucket_reports, pdf)
    duration = monotonic() - start
    GENERATION.observe(duration)
    row.state = "READY"
    row.data = {
        **row.data,
        "sha256": key,
        "inputs_sha256": inputs_key,
        "seconds": duration,
        "generated_at": generated_at,
        "source_manifest": {
            "flight": {"id": flight["id"], "revision": flight["revision"]},
            "analysis": {"id": analysis["id"], "revision": analysis["revision"]},
            "log_id": analysis["log_id"],
            "snapshot_id": flight["snapshot_id"],
            "as_tested_sha256": flight.get("as_tested_sha256"),
            "issues": [{"id": item["id"], "revision": item["revision"]} for item in issues],
            "runs": [{"id": item["id"], "revision": item["revision"]} for item in runs],
        },
    }
    await db("report").save(session, row, "generated", row.actor)

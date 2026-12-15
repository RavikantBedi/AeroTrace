"""Strict bounded log ingest and normalized time series."""

import asyncio
import hashlib
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

from fastapi import APIRouter, Query, Request
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from aerotrace_shared.errors import BadRequestError, ConflictError, PayloadTooLargeError

from . import storage
from .store import Actor, Data, Record, db, settings
from .telemetry_parser import MAX_BYTES

router = APIRouter()


async def parse_isolated(raw: bytes, suffix: str, deadline_seconds: float = 20) -> list[Data]:
    parser = Path(__file__).with_name("telemetry_parser.py").resolve()
    env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR") if key in os.environ}
    env["OPENBLAS_NUM_THREADS"] = "1"
    with TemporaryDirectory(prefix="aerotrace-parser-") as directory:
        env.update(TMP=directory, TEMP=directory, TMPDIR=directory)
        process = await asyncio.create_subprocess_exec(
            sys.executable, "-I", str(parser), suffix,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL, env=env, cwd=directory,
        )
        try:
            async with asyncio.timeout(deadline_seconds):
                stdout, _ = await process.communicate(raw)
        finally:
            if process.returncode is None:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
                await process.wait()
    if process.returncode == 2:
        raise ValueError("Invalid telemetry payload")
    if process.returncode != 0:
        raise RuntimeError("Telemetry parser process failed")
    points: list[Data] = json.loads(stdout)
    return points


@router.post("/telemetry", status_code=202)
async def upload(flight_id: UUID, filename: str, request: Request, actor: Actor) -> Data:
    flight = await db("flight").get("flight", str(flight_id))
    if flight["state"] == "PLANNED":
        raise ConflictError("Record the pre-flight checklist first")
    suffix = Path(filename).suffix.lower().lstrip(".")
    if suffix not in {"csv", "json", "bin", "ulg"} or len(filename) > 128:
        raise BadRequestError("Use CSV, JSON, ULog or DataFlash")
    buf = bytearray()
    async for chunk in request.stream():
        if len(buf) + len(chunk) > MAX_BYTES:
            raise PayloadTooLargeError("Maximum log size is 8 MiB")
        buf.extend(chunk)
    raw = bytes(buf)
    magic = {"bin": bytes.fromhex("a39580"), "ulg": bytes.fromhex("554c6f67011235"), "json": b"["}
    if not raw or (suffix in magic and not raw.lstrip().startswith(magic[suffix])):
        raise BadRequestError("File signature does not match extension")
    if suffix == "csv" and b"seconds" not in raw[:512].partition(b"\n")[0]:
        raise BadRequestError("CSV needs a seconds column")
    checksum = hashlib.sha256(raw).hexdigest()
    telemetry = db("telemetry")
    async with telemetry.write() as session:
        await session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": checksum})
        old = await session.scalar(select(Record).where(Record.natural_key == checksum))
        if old:
            if old.parent != str(flight_id):
                raise ConflictError("Log already associated with another flight")
            return {**old.view(), "duplicate": True}
        await asyncio.to_thread(storage.put, settings.minio_bucket_telemetry, raw)
        from .store import record

        row = record(
            "log",
            {
                "flight_id": str(flight_id), "format": suffix, "sha256": checksum, "size": len(raw),
                "as_tested_sha256": flight.get("as_tested_sha256"),
            },
            "UPLOADED",
            str(flight_id),
            checksum,
        )
        return await telemetry.save(session, row, "log.uploaded", actor.sub)


async def process_log(session: AsyncSession, row: Record) -> None:
    telemetry = db("telemetry")
    if row.state == "UPLOADED":
        row.state = "VALIDATED"
    elif row.state == "VALIDATED":
        row.state = "PARSING"
    else:
        raw = await asyncio.to_thread(storage.read, settings.minio_bucket_telemetry, row.data["sha256"])
        points = await parse_isolated(raw, row.data["format"])
        for i in range(0, len(points), 1000):
            await session.execute(
                text("""INSERT INTO samples(log_id, seconds, values_json)
                VALUES (:id, :seconds, CAST(:sample AS jsonb))"""),
                [{"id": row.id, "seconds": p["seconds"], "sample": json.dumps(p)} for p in points[i : i + 1000]],
            )
        row.data = {**row.data, "count": len(points)}
        row.state = "PARSED"
    await telemetry.save(session, row, "log." + row.state.lower(), row.actor)


@router.get("/telemetry/{log_id}/samples")
async def samples(log_id: UUID, limit: int = Query(1000, ge=1, le=50000), offset: int = Query(0, ge=0)) -> list[Data]:
    async with db("telemetry").sessions() as session:
        values = await session.scalars(
            text("""SELECT values_json FROM samples
            WHERE log_id=:id ORDER BY seconds LIMIT :limit OFFSET :offset"""),
            {"id": str(log_id), "limit": limit, "offset": offset},
        )
        return list(values)

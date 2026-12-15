"""Strict bounded log ingest and normalized time series."""

import asyncio
import csv
import hashlib
import io
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Query, Request
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from aerotrace_shared.errors import BadRequestError, ConflictError, PayloadTooLargeError

from . import storage
from .store import Actor, Data, Record, db, settings

router = APIRouter()
MAX_BYTES = 8 * 1024 * 1024
MAX_ROWS = 50000
FIELDS = {
    "seconds",
    "altitude",
    "speed",
    "battery",
    "gps",
    "vibration",
    "roll",
    "pitch",
    "yaw",
    "lat",
    "lon",
    "position_error",
    "link",
    "climb",
}


def normalize(rows: Any) -> list[Data]:
    result: list[Data] = []
    for raw in rows:
        if len(result) >= MAX_ROWS or not isinstance(raw, dict) or set(raw) - FIELDS:
            raise ValueError("Unknown columns or sample limit exceeded")
        point = {k: float(v) for k, v in raw.items() if v is not None and v != ""}
        if len(point) < 2 or not all(math.isfinite(x) for x in point.values()):
            raise ValueError("Expected finite measurements")
        if point.get("seconds", -1) < 0 or (result and point["seconds"] <= result[-1]["seconds"]):
            raise ValueError("Elapsed seconds must increase")
        if abs(point.get("lat", 0)) > 90 or abs(point.get("lon", 0)) > 180:
            raise ValueError("Invalid coordinates")
        result.append(point)
    if len(result) < 2:
        raise ValueError("At least two samples required")
    return result


def binary_rows(raw: bytes, suffix: str) -> list[Data]:
    points: dict[int, Data] = {}
    if suffix == "ulg":
        from pyulog import ULog

        log = ULog(
            io.BytesIO(raw), ["vehicle_local_position", "battery_status", "vehicle_global_position", "sensor_gps"]
        )
        if log.file_corruption:
            raise ValueError("Corrupt ULog")
        for dataset in log.data_list:
            fields = dataset.data
            for i, stamp in enumerate(fields["timestamp"]):
                point = points.setdefault(int(stamp), {})
                for source, target in (
                    ("alt", "altitude"),
                    ("lat", "lat"),
                    ("lon", "lon"),
                    ("voltage_v", "battery"),
                    ("satellites_used", "gps"),
                ):
                    if source in fields:
                        point[target] = float(fields[source][i])
                if "z" in fields:
                    point["altitude"] = -float(fields["z"][i])
                if "vx" in fields and "vy" in fields:
                    point["speed"] = math.hypot(fields["vx"][i], fields["vy"][i])
    else:
        from pymavlink.DFReader import DFReader_binary

        with TemporaryDirectory() as folder:
            path = Path(folder) / "log.bin"
            path.write_bytes(raw)
            reader = DFReader_binary(str(path))
            try:
                while (msg := reader.recv_msg()) is not None:
                    if msg.get_type() not in {"GPS", "BAT", "ATT", "VIBE", "BARO"} or not hasattr(msg, "TimeUS"):
                        continue
                    point = points.setdefault(int(msg.TimeUS), {})
                    for source, target in (
                        ("Alt", "altitude"),
                        ("Spd", "speed"),
                        ("NSats", "gps"),
                        ("Lat", "lat"),
                        ("Lng", "lon"),
                        ("Volt", "battery"),
                        ("VibeX", "vibration"),
                        ("Roll", "roll"),
                        ("Pitch", "pitch"),
                        ("Yaw", "yaw"),
                    ):
                        if hasattr(msg, source):
                            point[target] = float(getattr(msg, source))
                    if len(points) > MAX_ROWS:
                        raise ValueError("Sample limit exceeded")
            finally:
                reader.close()
    first = min(points)
    return normalize({"seconds": (t - first) / 1e6, **points[t]} for t in sorted(points) if points[t])


def parse(raw: bytes, suffix: str) -> list[Data]:
    if suffix == "csv":
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
        if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError("Invalid CSV header")
        return normalize(reader)
    if suffix == "json":
        rows = json.loads(raw)
        if not isinstance(rows, list):
            raise ValueError("Expected an array of samples")
        return normalize(rows)
    if suffix not in {"bin", "ulg"}:
        raise ValueError("Unsupported file type")
    return binary_rows(raw, suffix)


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
        points = await asyncio.to_thread(parse, raw, row.data["format"])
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

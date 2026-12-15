"""Reproducible, versioned screening of synthetic measurements."""

import asyncio
import math
import statistics
from bisect import bisect_left
from datetime import datetime
from time import monotonic
from uuid import UUID, uuid4

from fastapi import APIRouter
from sqlalchemy import select, text

from aerotrace_events import EventEnvelope, parse_payload
from aerotrace_shared.kafka import MessageContext

from .store import Data, Record, db, record
from .telemetry import samples

router = APIRouter()
RULE_VERSION = "synthetic-1"
# These are fixture expectations for the synthetic dataset only.
RULES = {
    "battery": (10.5, None, "HIGH"),
    "vibration": (None, 12.0, "HIGH"),
    "gps": (6.0, None, "MEDIUM"),
    "position_error": (None, 15.0, "MEDIUM"),
    "link": (1.0, None, "HIGH"),
}


def distance(point: Data, target: Data) -> float:
    lat = math.radians(point["lat"])
    return 111195 * math.hypot(point["lat"] - target["lat"], (point["lon"] - target["lon"]) * math.cos(lat))


def deviations(points: list[Data], plan: list[Data]) -> Data:
    route = [p for p in points if "lat" in p and "lon" in p]
    if not route or not plan:
        return {}
    times = [p["seconds"] for p in route]
    rows = []
    for target in plan:
        index = bisect_left(times, target["seconds"])
        window = route[max(0, index - 1) : index + 1]
        nearest = min(window, key=lambda p: abs(p["seconds"] - target["seconds"]))
        rows.append(
            {
                "seconds": target["seconds"],
                "distance_m": round(distance(nearest, target), 2),
                "time_delta": nearest["seconds"] - target["seconds"],
                "altitude_delta": nearest["altitude"] - target["altitude"] if "altitude" in nearest else None,
            }
        )
    matched = sum(r["distance_m"] <= 15 and abs(r["time_delta"]) <= 5 for r in rows)
    return {
        "waypoints": rows,
        "completion_pct": round(100 * matched / len(rows), 1),
        "mean_deviation_m": round(statistics.mean(r["distance_m"] for r in rows), 2),
    }


def analyze(points: list[Data], flight: Data, log_id: str) -> Data:
    metrics = {"duration": points[-1]["seconds"] - points[0]["seconds"]}
    anomalies: list[Data] = []
    active: set[str] = set()
    measured: dict[str, list[float]] = {}
    previous = None
    for point in points:
        if "altitude" in point and previous:
            rate = (point["altitude"] - previous["altitude"]) / (point["seconds"] - previous["seconds"])
            measured.setdefault("vertical_rate", []).append(rate)
        if "altitude" in point:
            previous = point
        for name, value in point.items():
            if name in {"lat", "lon", "seconds"}:
                continue
            measured.setdefault(name, []).append(value)
            if name not in RULES:
                continue
            low, high, severity = RULES[name]
            if (low is None or value >= low) and (high is None or value <= high):
                active.discard(name)
            elif name not in active:
                active.add(name)
                if len(anomalies) < 500:
                    anomalies.append(
                        {
                            "id": str(uuid4()),
                            "flight_id": flight["id"],
                            "vehicle_id": flight["vehicle_id"],
                            "timestamp": point["seconds"],
                            "type": name + "_excursion",
                            "metric": name,
                            "severity": severity,
                            "observed_value": value,
                            "expected_range": [low, high],
                            "confidence": 1.0,
                            "evidence": log_id,
                            "rule_version": RULE_VERSION,
                        }
                    )
                else:
                    raise ValueError("Too many excursions for a single analysis")
    for name, values in measured.items():
        metrics[name + "_min"] = min(values)
        metrics[name + "_max"] = max(values)
        metrics[name + "_mean"] = round(statistics.mean(values), 4)
    if "link" in measured:
        metrics["link_events"] = sum(a["metric"] == "link" for a in anomalies)
    return {
        "flight_id": flight["id"],
        "vehicle_id": flight["vehicle_id"],
        "snapshot_id": flight["snapshot_id"],
        "log_id": log_id,
        "metrics": metrics,
        "anomalies": anomalies,
        "rules": RULE_VERSION,
        "plan": deviations(points, flight["waypoints"]),
        "timeline": points[:: max(1, math.ceil(len(points) / 400))],
    }


async def consume(event: EventEnvelope, context: MessageContext) -> None:
    if event.event_type != "telemetry.log.parsed":
        return
    payload = parse_payload(event).model_dump()
    log_id = payload["resource_id"]
    analytics = db("analytics")
    async with analytics.write() as session:
        await session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:id))"), {"id": log_id})
        if await session.scalar(select(Record).where(Record.natural_key == log_id)):
            return
        flight = await db("flight").get("flight", payload["data"]["flight_id"])
        started = monotonic()
        points = await samples(UUID(log_id), 50000, 0)
        data = await asyncio.to_thread(analyze, points, flight, log_id)
        data["processing_seconds"] = monotonic() - started
        row = record("analysis", data, "COMPLETE", flight["id"], log_id)
        await analytics.save(session, row, "analysis.completed", payload["updated_by"])
        for item in data["anomalies"]:
            anomaly = record("anomaly", item, "DETECTED", flight["id"])
            anomaly.id = item["id"]
            await analytics.save(session, anomaly, "anomaly.detected", row.actor)


def compare(before: Data, after: Data) -> Data:
    left, right = before["metrics"], after["metrics"]
    return {
        "before": before["id"],
        "after": after["id"],
        "delta": {k: round(right[k] - left[k], 4) for k in left.keys() & right.keys()},
        "anomalies": [len(before["anomalies"]), len(after["anomalies"])],
    }


@router.get("/analytics/compare")
async def comparison(before: UUID, after: UUID) -> Data:
    analytics = db("analytics")
    return compare(await analytics.get("analysis", str(before)), await analytics.get("analysis", str(after)))


@router.get("/analytics/{analysis_id}")
async def read_analysis(analysis_id: UUID) -> Data:
    return await db("analytics").get("analysis", str(analysis_id))


@router.get("/analytics/{analysis_id}/baseline")
async def baseline(analysis_id: UUID, by_snapshot: bool = False) -> Data:
    analytics = db("analytics")
    current = await analytics.get("analysis", str(analysis_id))
    field = "snapshot_id" if by_snapshot else "vehicle_id"
    async with analytics.sessions() as session:
        rows = await session.scalars(
            select(Record).where(
                Record.kind == "analysis",
                Record.data[field].as_string() == current[field],
                Record.created_at < datetime.fromisoformat(current["created_at"]),
            )
        )
        series: dict[str, list[float]] = {}
        for row in rows:
            for name, value in row.data["metrics"].items():
                series.setdefault(name, []).append(value)
    result = {}
    for name, values in series.items():
        result[name] = {
            "n": len(values),
            "mean": statistics.mean(values),
            "median": statistics.median(values),
            "stddev": statistics.pstdev(values),
            "p95": sorted(values)[math.ceil(len(values) * 0.95) - 1],
        }
    return result

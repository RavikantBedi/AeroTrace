"""Decode telemetry without application settings or service dependencies."""

import csv
import io
import json
import math
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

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


def normalize(rows: Any) -> list[dict[str, float]]:
    result: list[dict[str, float]] = []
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


def binary_rows(raw: bytes, suffix: str) -> list[dict[str, float]]:
    points: dict[int, dict[str, float]] = {}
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
                if len(points) > MAX_ROWS:
                    raise ValueError("Sample limit exceeded")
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


def parse(raw: bytes, suffix: str) -> list[dict[str, float]]:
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


def main() -> int:
    if sys.platform.startswith("linux"):
        import resource

        memory = 768 * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
        resource.setrlimit(resource.RLIMIT_CPU, (12, 12))
    try:
        raw = sys.stdin.buffer.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            return 2
        points = parse(raw, sys.argv[1])
        payload = json.dumps(points, allow_nan=False, separators=(",", ":"))
    except (ValueError, TypeError, KeyError, IndexError):
        return 2
    print(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

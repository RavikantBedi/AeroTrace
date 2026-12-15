"""Evidence requirements for approving a flight test run."""

from itertools import pairwise
from uuid import UUID

from pydantic import Field, FiniteFloat, model_validator
from sqlalchemy import select

from aerotrace_shared.errors import BadRequestError

from .store import Data, Input, Record, db
from .telemetry import samples
from .telemetry_parser import FIELDS, MAX_ROWS


class MeasurementLimits(Input):
    minimum: FiniteFloat | None = None
    maximum: FiniteFloat | None = None

    @model_validator(mode="after")
    def validate_limits(self) -> "MeasurementLimits":
        if self.minimum is None and self.maximum is None:
            raise ValueError("Enter a minimum or maximum")
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValueError("Minimum must not exceed maximum")
        return self


class TelemetryCriteria(Input):
    segment_start: FiniteFloat = Field(ge=0)
    segment_end: FiniteFloat = Field(gt=0)
    minimum_samples: int = Field(ge=2, le=MAX_ROWS)
    maximum_gap: FiniteFloat = Field(gt=0)
    required_channels: set[str] = Field(min_length=1)
    limits: dict[str, MeasurementLimits] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_segment(self) -> "TelemetryCriteria":
        if self.segment_end <= self.segment_start:
            raise ValueError("The segment end must follow the start")
        if self.required_channels - (FIELDS - {"seconds"}):
            raise ValueError("Unknown telemetry channel")
        if self.limits and self.limits.keys() != self.required_channels:
            raise ValueError("Provide measurement limits for each required channel")
        return self


def validate_coverage(criteria: TelemetryCriteria, points: list[Data]) -> None:
    for channel in sorted(criteria.required_channels):
        times = [
            point["seconds"] for point in points
            if channel in point and criteria.segment_start <= point["seconds"] <= criteria.segment_end
        ]
        bounds = [criteria.segment_start, *times, criteria.segment_end]
        if len(times) < criteria.minimum_samples or any(
            end - start > criteria.maximum_gap for start, end in pairwise(bounds)
        ):
            raise BadRequestError(f"Incomplete retest coverage for {channel} in the required test segment")


def measure_outcome(criteria: TelemetryCriteria, points: list[Data]) -> Data:
    validate_coverage(criteria, points)
    measurements: Data = {}
    for channel, limits in sorted(criteria.limits.items()):
        values = [
            point[channel] for point in points
            if channel in point and criteria.segment_start <= point["seconds"] <= criteria.segment_end
        ]
        low, high = min(values), max(values)
        failures = sum(
            (limits.minimum is not None and value < limits.minimum)
            or (limits.maximum is not None and value > limits.maximum)
            for value in values
        )
        measurements[channel] = {"minimum": low, "maximum": high, "samples": len(values), "violations": failures}
    status = "COVERAGE_ONLY"
    if measurements:
        status = "FAIL" if any(item["violations"] for item in measurements.values()) else "PASS"
    return {"status": status, "measurements": measurements}


async def approved_coverage(run: Data, flight: Data, criteria: TelemetryCriteria) -> Data:
    if flight["state"] != "COMPLETE" or not flight.get("as_tested_sha256"):
        raise BadRequestError("Complete the flight and capture its as-tested manifest before approval")
    async with db("analytics").sessions() as session:
        analysis = await session.scalar(select(Record).where(
            Record.kind == "analysis", Record.parent == flight["id"], Record.natural_key == run["evidence"],
        ))
    if analysis is None:
        raise BadRequestError("Use an analyzed telemetry log ID from the test flight")
    log_id = analysis.data["log_id"]
    log = await db("telemetry").get("log", log_id)
    if log.get("as_tested_sha256") != flight["as_tested_sha256"]:
        raise BadRequestError("Telemetry is missing the approved as-tested manifest binding")
    measured = measure_outcome(criteria, await samples(UUID(log_id), MAX_ROWS, 0))
    return {
        "analysis_id": analysis.id,
        "log_id": log_id,
        "as_tested_sha256": flight["as_tested_sha256"],
        "criteria": criteria.model_dump(mode="json"),
        "case_revision": run["case_revision"],
        "measured_outcome": measured,
    }

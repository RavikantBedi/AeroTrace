"""Controlled issue transitions with durable evidence of every human decision."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter
from sqlalchemy import select

from aerotrace_shared.db import utcnow
from aerotrace_shared.errors import BadRequestError, ConflictError

from .analytics import compare
from .store import Actor, Data, Input, Record, Text, db, fetch, record, require

router = APIRouter()
STEPS = {
    "OPEN": "INVESTIGATING",
    "INVESTIGATING": "ACTION_REQUIRED",
    "ACTION_REQUIRED": "RETEST_REQUIRED",
    "RETEST_REQUIRED": "VERIFICATION",
    "VERIFICATION": "CLOSED",
}


class Issue(Input):
    anomaly_id: UUID
    name: Text
    category: Literal["ISSUE", "NCR", "CAPA"] = "NCR"
    part_id: UUID | None = None
    order_id: UUID | None = None
    run_id: UUID | None = None


class Decision(Input):
    revision: int
    evidence: Text
    preventive: Text | None = None
    retest_run_id: UUID | None = None
    reject: bool = False


@router.post("/issues", status_code=201)
async def create_issue(body: Issue, actor: Actor) -> Data:
    anomaly = await db("analytics").get("anomaly", str(body.anomaly_id))
    flight = await db("flight").get("flight", anomaly["flight_id"])
    if body.part_id and str(body.part_id) not in {p["part_id"] for p in flight["parts"]}:
        raise BadRequestError("Part was absent at flight capture")
    if body.order_id:
        order = await db("production").get("order", str(body.order_id))
        if order["vehicle_id"] != flight["vehicle_id"]:
            raise BadRequestError("Order belongs to another vehicle")
    case_id = None
    if body.run_id:
        run = await db("test").get("run", str(body.run_id))
        if run["flight_id"] != flight["id"]:
            raise BadRequestError("Run belongs to another flight")
        case_id = run["case_id"]
    data = {
        **body.model_dump(mode="json"),
        "flight_id": flight["id"],
        "vehicle_id": flight["vehicle_id"],
        "snapshot_id": flight["snapshot_id"],
        "case_id": case_id,
        "severity": anomaly["severity"],
        "opened_by": actor.sub,
        "history": [],
    }
    return await db("issue").create(
        record("issue", data, "OPEN", flight["id"], str(body.anomaly_id)), "created", actor.sub
    )


async def transition(key: str, body: Decision, actor: Actor, approve: bool) -> Data:
    issues = db("issue")
    async with issues.write() as session:
        row = await fetch(session, "issue", key, True)
        if row.revision != body.revision or row.state not in STEPS or approve != (row.state == "VERIFICATION"):
            raise ConflictError("Issue stage changed or transition unavailable")
        data = row.data.copy()
        target = "REJECTED" if body.reject else STEPS[row.state]
        action = "transitioned"
        if body.reject or approve:
            require(actor, "engineering:approve")
        if target == "ACTION_REQUIRED":
            data["root_cause"] = body.evidence
        if target == "RETEST_REQUIRED":
            if not body.preventive:
                raise BadRequestError("Record a separate preventive action")
            data.update(corrective=body.evidence, preventive=body.preventive)
            action = "action.created"
        if target in {"VERIFICATION", "CLOSED"}:
            retest_run_id = body.retest_run_id if target == "VERIFICATION" else data.get("retest_run_id")
            if not retest_run_id:
                raise BadRequestError("Select an approved retest")
            run = await db("test").get("run", str(retest_run_id))
            original = await db("flight").get("flight", data["flight_id"])
            retest = await db("flight").get("flight", run["flight_id"])
            action_recorded_at = next(
                entry["at"] for entry in reversed(data["history"]) if entry["state"] == "RETEST_REQUIRED"
            )
            if (
                run["state"] != "APPROVED"
                or run["result"] != "PASS"
                or retest["id"] == original["id"]
                or retest["created_at"] <= action_recorded_at
                or retest["vehicle_id"] != original["vehicle_id"]
                or retest["campaign_id"] != original["campaign_id"]
                or (data["case_id"] and data["case_id"] != run["case_id"])
            ):
                raise BadRequestError("A passing approved repeat of the test is required")
            analytics = db("analytics")
            anomaly = await analytics.get("anomaly", data["anomaly_id"])
            async with analytics.sessions() as evidence_session:
                source = await evidence_session.scalar(select(Record).where(
                    Record.kind == "analysis", Record.parent == original["id"],
                    Record.natural_key == anomaly["evidence"],
                ))
                after = await evidence_session.scalar(select(Record).where(
                    Record.kind == "analysis", Record.parent == retest["id"],
                    Record.natural_key == run["evidence"],
                ))
            if source is None or after is None:
                raise BadRequestError("The approved retest must reference a telemetry log from the repeat flight")
            metric = anomaly["metric"]
            if after.data["rules"] != anomaly["rule_version"] or metric + "_min" not in after.data["metrics"]:
                raise BadRequestError("Missing comparable telemetry evidence")
            if any(item["metric"] == metric for item in after.data["anomalies"]):
                raise BadRequestError("The approved retest still contains the linked metric excursion")
            acceptance = run.get("telemetry_acceptance")
            if (
                not acceptance
                or acceptance.get("measured_outcome", {}).get("status") != "PASS"
                or acceptance["analysis_id"] != after.id
                or acceptance["as_tested_sha256"] != retest.get("as_tested_sha256")
            ):
                raise BadRequestError("Approve a measured PASS against versioned telemetry limits first")
            criteria = acceptance["criteria"]
            if (
                metric not in criteria["required_channels"]
                or not criteria["segment_start"] <= anomaly["timestamp"] <= criteria["segment_end"]
            ):
                raise BadRequestError("The acceptance criteria must cover the original metric and excursion time")
            data.update(
                retest_run_id=run["id"], retest_log_id=after.data["log_id"],
                retest_analysis_id=after.id, comparison=compare(source.view(), after.view()),
            )
            if target == "CLOSED":
                contributors = {
                    data.get("opened_by"), run.get("submitted_by"),
                    *(entry["by"] for entry in data["history"]),
                }
                if actor.sub in contributors:
                    raise ConflictError("Issue closure requires a reviewer independent of issue and retest authors")
                data.update(closure_verification={"version": 2, "approved_by": actor.sub, **acceptance})
                action = "verified"
        data["history"] = [
            *data["history"],
            {"state": target, "by": actor.sub, "at": utcnow().isoformat(), "evidence": body.evidence},
        ]
        row.state, row.data = target, data
        return await issues.save(session, row, action, actor.sub)


@router.post("/issues/{key}/advance")
async def advance(key: UUID, body: Decision, actor: Actor) -> Data:
    return await transition(str(key), body, actor, False)


@router.post("/issues/{key}/approve")
async def verify(key: UUID, body: Decision, actor: Actor) -> Data:
    return await transition(str(key), body, actor, True)

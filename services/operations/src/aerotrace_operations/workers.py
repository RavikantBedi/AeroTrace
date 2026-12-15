"""Postgres queues with row leases released automatically on process failure."""

import asyncio
import logging

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from .reports import generate
from .store import Record, db
from .telemetry import process_log

logger = logging.getLogger("operations.jobs")


async def step(domain: str) -> bool:
    database = db(domain)
    async with database.write() as session:
        stmt = select(Record).where(Record.state.in_(["UPLOADED", "VALIDATED", "PARSING", "QUEUED"]))
        row = await session.scalar(stmt.order_by(Record.created_at).limit(1).with_for_update(skip_locked=True))
        if row is None:
            return False
        try:
            async with session.begin_nested():
                if domain == "report":
                    await generate(session, row)
                else:
                    await process_log(session, row)
        except Exception as exc:
            await session.refresh(row)
            attempts = row.data.get("attempts", 0) + 1
            invalid = isinstance(exc, (ValueError, TypeError, KeyError, IndexError))
            logger.warning("job %s failed on attempt %d (%s)", row.id, attempts, type(exc).__name__)
            row.data = {**row.data, "attempts": attempts}
            if attempts >= 3 or (domain == "telemetry" and invalid):
                row.state = "FAILED"
                if domain == "report":
                    reason = "PDF generation failed"
                elif invalid:
                    reason = "Log format, measurements or timestamps invalid"
                elif isinstance(exc, TimeoutError):
                    reason = "Telemetry parsing exceeded the time limit"
                else:
                    reason = "Telemetry processing failed after retry"
                row.data = {**row.data, "reason": reason}
                await database.save(session, row, "failed" if domain == "report" else "log.failed", row.actor)
            return False
    return True


async def worker(domain: str) -> None:
    while True:
        try:
            busy = await step(domain)
        except (SQLAlchemyError, OSError):
            logger.exception("Queue unavailable")
            busy = False
        await asyncio.sleep(0.05 if busy else 1.0)

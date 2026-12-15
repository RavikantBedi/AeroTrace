"""Provision only the new development databases, then apply the versioned schema."""

import asyncio

import asyncpg
from sqlalchemy import Table, text
from sqlalchemy.engine import make_url

from aerotrace_events.registry import ENGINEERING_EVENTS
from aerotrace_shared.outbox import OutboxEvent

from .store import Database, Record, database_url, settings


async def migrate() -> None:
    for domain in ENGINEERING_EVENTS:
        url = make_url(database_url(domain))
        if not settings.is_production and url.host in {"localhost", "127.0.0.1"} and url.database == f"{domain}_db":
            admin = await asyncpg.connect(
                url.set(drivername="postgresql", database="postgres").render_as_string(hide_password=False)
            )
            try:
                if not await admin.fetchval("SELECT 1 FROM pg_database WHERE datname=$1", url.database):
                    await admin.execute(f'CREATE DATABASE "{domain.value}_db"')
            finally:
                await admin.close()
        database = Database(domain)
        async with database.engine.begin() as conn:
            await conn.execute(text("CREATE TABLE IF NOT EXISTS schema_versions (version int PRIMARY KEY)"))
            await conn.execute(text("LOCK TABLE schema_versions IN EXCLUSIVE MODE"))
            if not await conn.scalar(text("SELECT 1 FROM schema_versions WHERE version=1")):
                for table in (Record.__table__, OutboxEvent.__table__):
                    if isinstance(table, Table):
                        await conn.run_sync(table.create)
                if domain == "ai":
                    await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
                    await conn.execute(
                        text("""CREATE TABLE evidence_chunks (
                        document_id text REFERENCES engineering_records(id), ordinal int, content text,
                        embedding vector, model text, PRIMARY KEY(document_id, ordinal))""")
                    )
                if domain == "telemetry":
                    await conn.execute(
                        text("""CREATE TABLE samples (
                        log_id text REFERENCES engineering_records(id), seconds double precision,
                        values_json jsonb, PRIMARY KEY(log_id, seconds))""")
                    )
                await conn.execute(text("INSERT INTO schema_versions VALUES (1)"))
        await database.engine.dispose()
        print(domain, "schema ready")


if __name__ == "__main__":
    asyncio.run(migrate())

"""Local recovery rehearsal. Restore only to newly created temporary databases."""

import hashlib
import json
import shutil
import subprocess
import time
import uuid
from pathlib import Path

import redis

from aerotrace_events.registry import ENGINEERING_EVENTS


def postgres(*args: str, content: bytes | None = None) -> bytes:
    docker = shutil.which("docker")
    if not docker:
        raise RuntimeError("Docker CLI required")
    # Arguments are fixed commands, enum database names and validated table identifiers.
    return subprocess.run(  # noqa: S603 - no shell or external command input
        [docker, "compose", "exec", "-T", "postgres", *args], check=True, input=content, stdout=subprocess.PIPE
    ).stdout


def sql(database: str, statement: str) -> bytes:
    return postgres("psql", "-U", "aerotrace", "-d", database, "-At", "-c", statement)


def main() -> None:
    start = time.monotonic()
    results: dict[str, object] = {}
    for domain in ["identity", "vehicle", "inventory", "audit", *ENGINEERING_EVENTS]:
        database = domain + "_db"
        backup = postgres("pg_dump", "-U", "aerotrace", "-Fc", database)
        scratch = "restore_" + uuid.uuid4().hex
        postgres("createdb", "-U", "aerotrace", scratch)
        try:
            postgres("pg_restore", "--exit-on-error", "-U", "aerotrace", "-d", scratch, content=backup)
            query = "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename"
            tables = sql(scratch, query).decode().splitlines()
            if not tables or sql(database, query) != sql(scratch, query):
                raise RuntimeError("Schema mismatch")
            for table in tables:
                if not table.replace("_", "").isalnum():
                    raise ValueError("Unexpected identifier")
                if table in {"outbox_events", "processed_events", "audit_events"}:
                    continue
                count = 'SELECT count(*) FROM "' + table + '"'  # noqa: S608 - identifier validated above
                if sql(database, count) != sql(scratch, count):
                    raise RuntimeError(f"Row count mismatch for {table}")
            results[database] = {"tables": len(tables), "archive_bytes": len(backup)}
        finally:
            postgres("dropdb", "-U", "aerotrace", scratch)
    cache = redis.Redis(host="127.0.0.1", socket_timeout=5)
    source = "rehearsal:" + uuid.uuid4().hex
    cache.set(source, "synthetic", ex=60)
    cache.restore(source + ":copy", 60000, cache.dump(source))
    if cache.get(source + ":copy") != b"synthetic":
        raise RuntimeError("Redis restore failed")
    results["redis"] = "synthetic key dump and restore"
    files = list(Path("data/generated/evidence").glob("*/*"))
    results["objects_checked"] = sum(hashlib.sha256(p.read_bytes()).hexdigest() == p.name for p in files)
    if results["objects_checked"] != len(files):
        raise RuntimeError("Local checksum mismatch")
    results["seconds"] = round(time.monotonic() - start, 2)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()

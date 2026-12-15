"""Offline evidence retrieval. Models can rank citations but cannot execute commands."""

import asyncio
import hashlib
import json
import re
from uuid import UUID

import httpx
from fastapi import APIRouter
from pydantic import Field
from sqlalchemy import text

from aerotrace_shared.errors import ServiceUnavailableError

from .store import Actor, Data, Input, Text, db, record, settings

router = APIRouter()
UNKNOWN = "I do not have enough evidence to determine the cause."


class Document(Input):
    name: Text
    content: str = Field(min_length=1, max_length=32000)
    flight_id: UUID | None = None


class Question(Input):
    flight_id: UUID
    question: Text


def words(value: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]{3,}", value.lower())) - {
        "the",
        "and",
        "for",
        "why",
        "did",
        "what",
        "how",
        "was",
        "this",
    }


async def embed(chunks: list[str]) -> tuple[str, list[list[float]]]:
    if settings.embedding_base_url and settings.embedding_model:
        try:
            async with httpx.AsyncClient(timeout=8, trust_env=False) as client:
                response = await client.post(
                    settings.embedding_base_url.rstrip("/") + "/embeddings",
                    json={"model": settings.embedding_model, "input": chunks},
                )
                response.raise_for_status()
                return settings.embedding_model, [r["embedding"] for r in response.json()["data"]]
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise ServiceUnavailableError("Embedding provider unavailable") from exc
    vectors = []
    for chunk in chunks:
        vector = [0.0] * 384
        for term in words(chunk):
            vector[int.from_bytes(hashlib.sha256(term.encode()).digest()[:4]) % 384] += 1
        vectors.append(vector)
    return "local-word-hash-v1", vectors


@router.post("/ai/documents", status_code=201)
async def index(body: Document, actor: Actor) -> Data:
    flight_id = str(body.flight_id) if body.flight_id else None
    if flight_id:
        await db("flight").get("flight", flight_id)
    chunks = [body.content[i : i + 900] for i in range(0, len(body.content), 800)]
    model, vectors = await embed(chunks)
    document = record(
        "document",
        {"name": body.name, "chunks": len(chunks), "model": model},
        "INDEXED",
        parent=flight_id,
        key=hashlib.sha256(body.content.encode()).hexdigest(),
    )
    ai = db("ai")
    async with ai.write() as session:
        data = await ai.save(session, document, "document.indexed", actor.sub)
        await session.execute(
            text("""INSERT INTO evidence_chunks(document_id,ordinal,content,embedding,model)
            VALUES (:id,:n,:chunk,CAST(:vector AS vector),:model)"""),
            [
                {"id": document.id, "n": n, "chunk": chunk, "vector": json.dumps(vector), "model": model}
                for n, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True))
            ],
        )
        return data


async def search(question: str, flight_id: str) -> list[Data]:
    model, vectors = await embed([question])
    async with db("ai").sessions() as session:
        rows = (
            await session.execute(
                text("""SELECT c.document_id,c.ordinal,c.content FROM evidence_chunks c
          JOIN engineering_records d ON d.id = c.document_id
          WHERE d.kind = 'document' AND d.parent = :flight_id AND c.model = :model
          ORDER BY c.embedding <=> CAST(:vector AS vector) LIMIT 12"""),
                {"flight_id": flight_id, "model": model, "vector": json.dumps(vectors[0])},
            )
        ).mappings()
        candidates = sorted(rows, key=lambda r: len(words(question) & words(r["content"])), reverse=True)
        return [
            {"source": f"document/{r['document_id']}#{r['ordinal']}", "text": r["content"][:400]}
            for r in candidates
            if words(question) & words(r["content"])
        ][:3]


async def rank(question: str, citations: list[Data]) -> list[Data]:
    if not settings.llm_base_url or not settings.llm_model or not citations:
        return citations
    headers = {"Authorization": "Bearer " + settings.llm_api_key} if settings.llm_api_key else {}
    try:
        async with httpx.AsyncClient(timeout=8, trust_env=False) as client:
            response = await client.post(
                settings.llm_base_url.rstrip("/") + "/chat/completions",
                headers=headers,
                json={
                    "model": settings.llm_model,
                    "temperature": 0,
                    "messages": [
                        {
                            "role": "system",
                            "content": "Rank evidence by relevance. Return only a JSON array of integer indices.",
                        },
                        {"role": "user", "content": json.dumps([question, citations])},
                    ],
                },
            )
            response.raise_for_status()
            indices = json.loads(response.json()["choices"][0]["message"]["content"])
            if isinstance(indices, list) and all(type(i) is int and 0 <= i < len(citations) for i in indices):
                return [citations[i] for i in dict.fromkeys(indices)] or citations
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
        return citations
    return citations


@router.post("/ai/ask")
async def ask(body: Question, actor: Actor) -> Data:
    fid = str(body.flight_id)
    async with asyncio.timeout(25):
        flight = await db("flight").get("flight", fid)
        analyses = await db("analytics").list("analysis", fid)
        issues = await db("issue").list("issue", fid)
        runs = await db("test").list("run", fid)
        citations = []
        for issue in issues:
            if (
                issue["state"] == "CLOSED"
                and (issue.get("closure_verification") or {}).get("version") == 2
                and issue.get("root_cause")
            ):
                citations.append(
                    {
                        "source": "issue/" + issue["id"],
                        "text": "Recorded root cause: "
                        + issue["root_cause"]
                        + ". Corrective action: "
                        + issue.get("corrective", "pending"),
                    }
                )
        for analysis in analyses[:3]:
            for item in analysis["anomalies"][:10]:
                citations.append(
                    {
                        "source": "anomaly/" + item["id"],
                        "text": f"{item['metric']} = {item['observed_value']} at {item['timestamp']} s, "
                        f"rule {item['rule_version']}",
                    }
                )
        citations.extend(
            {"source": "run/" + run["id"], "text": run["result"] + " / " + run["evidence"]} for run in runs[:5]
        )
        citations.append(
            {"source": "snapshot/" + flight["snapshot_id"], "text": flight["name"] + " / " + flight["firmware"]}
        )
        citations.extend(await search(body.question, fid))
        selected = await rank(body.question, citations)
        causes = [c for c in citations if c["source"].startswith("issue/")]
        causal = bool(words(body.question) & {"why", "cause", "failed", "failure", "fail"})
        relevant = [c for c in selected if words(c["text"]) & words(body.question)]
        evidence = causes if causal else relevant
        answer = evidence[0]["text"] if evidence else UNKNOWN
        data = {
            "flight_id": fid,
            "question": body.question,
            "answer": answer,
            "citations": evidence[:1] + [c for c in selected if c not in evidence[:1]][:8],
            "mode": "Extractive evidence search",
        }
        return await db("ai").create(record("answer", data, "ANSWERED", fid), "question.answered", actor.sub)

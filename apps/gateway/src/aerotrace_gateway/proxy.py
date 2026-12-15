"""Reverse-proxy helper: forwards a request to an upstream service."""

from __future__ import annotations

import httpx
from fastapi import Request
from starlette.responses import Response

from aerotrace_shared.errors import UpstreamUnavailableError
from aerotrace_shared.logging import correlation_id_var, request_id_var

_HOP_BY_HOP = {
    "host",
    "content-length",
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
}


async def forward(request: Request, base_url: str, path: str) -> Response:
    """Proxy ``request`` to ``base_url + path`` and return the upstream response."""
    client: httpx.AsyncClient = request.app.state.http_client
    url = base_url.rstrip("/") + path

    headers = {k: v for k, v in request.headers.items() if k.lower() not in _HOP_BY_HOP}
    headers["x-request-id"] = request_id_var.get()
    headers["x-correlation-id"] = correlation_id_var.get()

    body = request.stream() if path == '/api/v1/telemetry' else await request.body()
    try:
        upstream = await client.request(
            request.method,
            url,
            params=request.query_params,
            content=body,
            headers=headers,
        )
    except httpx.HTTPError as exc:
        raise UpstreamUnavailableError("Upstream service is unavailable") from exc

    response_headers = {
        k: v for k, v in upstream.headers.items() if k.lower() not in _HOP_BY_HOP
    }
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        headers=response_headers,
        media_type=upstream.headers.get("content-type"),
    )

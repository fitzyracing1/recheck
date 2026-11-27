from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Iterable, Sequence

import httpx

from .fetch import (
    DEFAULT_MAX_BYTES,
    DEFAULT_TIMEOUT,
    DEFAULT_USER_AGENT,
    fetch_url,
    normalize_hash,
)
from .match import DEFAULT_FUZZY_THRESHOLD, match_quote
from .models import RecheckReport, SourceInput, SourceResult, SourceStatus


def parse_sources(raw: object) -> list[SourceInput]:
    """Accept a list of URLs, a list of source objects, or a wrapping document."""
    if raw is None:
        raise ValueError("no sources provided")
    if isinstance(raw, (str, bytes)):
        raise ValueError("sources must be a list or an object with a 'sources' key")
    if isinstance(raw, dict):
        if "sources" in raw:
            raw = raw["sources"]
        elif "urls" in raw:
            raw = raw["urls"]
        else:
            # A single source object.
            return [SourceInput.from_obj(raw)]
    if not isinstance(raw, list):
        raise ValueError("sources must be a list of URLs or source objects")
    if not raw:
        return []
    return [SourceInput.from_obj(item) for item in raw]


def _status_for(fetch, snapshot_hash: str | None) -> SourceStatus:
    if fetch.timed_out:
        return "timeout"
    if fetch.http_status in {404, 410}:
        return "gone"
    if fetch.blocked or fetch.http_status in {401, 403, 407, 429}:
        return "blocked"
    if fetch.http_status is None:
        return "error"
    if fetch.http_status >= 400:
        return "error"
    expected = normalize_hash(snapshot_hash)
    actual = normalize_hash(fetch.content_hash)
    if expected and actual and expected != actual:
        return "changed"
    return "ok"


async def recheck_sources(
    sources: Sequence[SourceInput] | Iterable[SourceInput],
    *,
    concurrency: int = 8,
    timeout: float = DEFAULT_TIMEOUT,
    fuzzy_threshold: float = DEFAULT_FUZZY_THRESHOLD,
    user_agent: str = DEFAULT_USER_AGENT,
    max_bytes: int = DEFAULT_MAX_BYTES,
    client: httpx.AsyncClient | None = None,
) -> RecheckReport:
    items = list(sources)
    sem = asyncio.Semaphore(max(1, concurrency))
    timeout_cfg = httpx.Timeout(timeout)

    async def _one(source: SourceInput, http: httpx.AsyncClient) -> SourceResult:
        started = asyncio.get_running_loop().time()
        async with sem:
            fetched = await fetch_url(http, source.url, max_bytes=max_bytes)
        elapsed_ms = int((asyncio.get_running_loop().time() - started) * 1000)
        status = _status_for(fetched, source.snapshot_hash)
        quotes = []
        if fetched.body:
            quotes = [
                match_quote(q, fetched.body, fuzzy_threshold=fuzzy_threshold)
                for q in source.quotes
            ]
        elif source.quotes:
            quotes = [
                match_quote(q, "", fuzzy_threshold=fuzzy_threshold) for q in source.quotes
            ]
        snapshot_match: bool | None = None
        expected = normalize_hash(source.snapshot_hash)
        actual = normalize_hash(fetched.content_hash)
        if expected and actual:
            snapshot_match = expected == actual
        return SourceResult(
            url=source.url,
            status=status,
            http_status=fetched.http_status,
            final_url=fetched.final_url,
            content_hash=fetched.content_hash,
            snapshot_hash=source.snapshot_hash,
            snapshot_match=snapshot_match,
            fetched_at=source.fetched_at,
            elapsed_ms=elapsed_ms,
            error=fetched.error,
            quotes=quotes,
        )

    async def _run(http: httpx.AsyncClient) -> list[SourceResult]:
        return list(await asyncio.gather(*(_one(s, http) for s in items)))

    if client is not None:
        results = await _run(client)
    else:
        headers = {"User-Agent": user_agent, "Accept": "text/html,application/json,text/plain,*/*"}
        async with httpx.AsyncClient(
            headers=headers,
            timeout=timeout_cfg,
            follow_redirects=True,
        ) as http:
            results = await _run(http)

    checked_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    return RecheckReport(checked_at=checked_at, sources=results)


def recheck_sources_sync(*args, **kwargs) -> RecheckReport:
    return asyncio.run(recheck_sources(*args, **kwargs))

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Optional

import httpx

DEFAULT_TIMEOUT = 15.0
DEFAULT_MAX_BYTES = 5 * 1024 * 1024
DEFAULT_USER_AGENT = "recheck/0.1.0 (+https://github.com/fitzyracing1/recheck)"


@dataclass
class FetchResult:
    url: str
    final_url: Optional[str] = None
    http_status: Optional[int] = None
    body: str = ""
    content_hash: Optional[str] = None
    error: Optional[str] = None
    timed_out: bool = False
    blocked: bool = False


def content_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalize_hash(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip().lower()
    if text.startswith("sha256:"):
        text = text[7:]
    return text or None


async def fetch_url(
    client: httpx.AsyncClient,
    url: str,
    *,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> FetchResult:
    try:
        async with client.stream("GET", url) as response:
            chunks: list[bytes] = []
            total = 0
            truncated = False
            async for chunk in response.aiter_bytes():
                if not chunk:
                    continue
                if total + len(chunk) > max_bytes:
                    chunks.append(chunk[: max_bytes - total])
                    total = max_bytes
                    truncated = True
                    break
                chunks.append(chunk)
                total += len(chunk)

            raw = b"".join(chunks)
            # Prefer the decoder httpx would have used; fall back to replace.
            encoding = response.encoding or "utf-8"
            try:
                body = raw.decode(encoding)
            except (LookupError, UnicodeDecodeError):
                body = raw.decode("utf-8", errors="replace")

            status = response.status_code
            result = FetchResult(
                url=url,
                final_url=str(response.url),
                http_status=status,
                body=body,
                content_hash=content_sha256(raw),
            )
            if truncated:
                result.error = f"truncated to {max_bytes} bytes"
            if status in {401, 403, 407, 429}:
                result.blocked = True
            return result
    except httpx.TimeoutException as exc:
        return FetchResult(url=url, timed_out=True, error=f"timeout: {exc}")
    except httpx.HTTPError as exc:
        return FetchResult(url=url, error=f"{type(exc).__name__}: {exc}")
    except Exception as exc:  # pragma: no cover - unexpected transport failures
        return FetchResult(url=url, error=f"{type(exc).__name__}: {exc}")

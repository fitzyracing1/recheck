import hashlib

import httpx
import pytest
import respx

from recheck.check import parse_sources, recheck_sources
from recheck.fetch import content_sha256
from recheck.models import SourceInput

PAGE = "<html><body><p>VideoOpenWeight is 0.0</p></body></html>"
PAGE_HASH = content_sha256(PAGE.encode("utf-8"))


def test_parse_plain_url_list():
    sources = parse_sources(["https://example.com", "https://example.org"])
    assert [s.url for s in sources] == ["https://example.com", "https://example.org"]


def test_parse_wrapped_objects():
    sources = parse_sources(
        {
            "sources": [
                {
                    "url": "https://example.com",
                    "quotes": ["hello"],
                    "snapshot_hash": "abc",
                    "fetched_at": "2026-11-26T00:00:00Z",
                }
            ]
        }
    )
    assert sources[0].quotes == ["hello"]
    assert sources[0].snapshot_hash == "abc"
    assert sources[0].fetched_at == "2026-11-26T00:00:00Z"


def test_parse_rejects_bad_input():
    with pytest.raises(ValueError):
        parse_sources("https://example.com")


@pytest.mark.asyncio
@respx.mock
async def test_ok_and_quote_found():
    respx.get("https://example.com/changelog").mock(
        return_value=httpx.Response(200, text=PAGE)
    )
    report = await recheck_sources(
        [SourceInput(url="https://example.com/changelog", quotes=["VideoOpenWeight", "nope-not-here-xyz"])]
    )
    src = report.sources[0]
    assert src.status == "ok"
    assert src.http_status == 200
    assert src.content_hash == PAGE_HASH
    assert src.quotes[0].found is True
    assert src.quotes[1].found is False
    assert report.ok is False


@pytest.mark.asyncio
@respx.mock
async def test_snapshot_hash_mismatch_is_changed():
    respx.get("https://example.com/page").mock(return_value=httpx.Response(200, text=PAGE))
    report = await recheck_sources(
        [
            SourceInput(
                url="https://example.com/page",
                quotes=["VideoOpenWeight"],
                snapshot_hash="0" * 64,
            )
        ]
    )
    src = report.sources[0]
    assert src.status == "changed"
    assert src.snapshot_match is False
    assert src.quotes[0].found is True


@pytest.mark.asyncio
@respx.mock
async def test_snapshot_hash_match_is_ok():
    respx.get("https://example.com/page").mock(return_value=httpx.Response(200, text=PAGE))
    report = await recheck_sources(
        [SourceInput(url="https://example.com/page", snapshot_hash="sha256:" + PAGE_HASH)]
    )
    src = report.sources[0]
    assert src.status == "ok"
    assert src.snapshot_match is True


@pytest.mark.asyncio
@respx.mock
async def test_gone_404():
    respx.get("https://example.com/missing").mock(
        return_value=httpx.Response(404, text="not found")
    )
    report = await recheck_sources(
        [SourceInput(url="https://example.com/missing", quotes=["anything"])]
    )
    src = report.sources[0]
    assert src.status == "gone"
    assert src.http_status == 404
    assert src.quotes[0].found is False


@pytest.mark.asyncio
@respx.mock
async def test_blocked_403():
    respx.get("https://example.com/private").mock(
        return_value=httpx.Response(403, text="nope")
    )
    report = await recheck_sources([SourceInput(url="https://example.com/private")])
    assert report.sources[0].status == "blocked"
    assert report.sources[0].http_status == 403


@pytest.mark.asyncio
@respx.mock
async def test_timeout():
    respx.get("https://example.com/slow").mock(side_effect=httpx.TimeoutException("took too long"))
    report = await recheck_sources([SourceInput(url="https://example.com/slow")])
    assert report.sources[0].status == "timeout"
    assert report.sources[0].error is not None


@pytest.mark.asyncio
@respx.mock
async def test_concurrent_fetches():
    respx.get("https://example.com/a").mock(return_value=httpx.Response(200, text="alpha"))
    respx.get("https://example.com/b").mock(return_value=httpx.Response(200, text="beta"))
    report = await recheck_sources(
        [
            SourceInput(url="https://example.com/a", quotes=["alpha"]),
            SourceInput(url="https://example.com/b", quotes=["beta"]),
        ],
        concurrency=2,
    )
    assert [s.status for s in report.sources] == ["ok", "ok"]
    assert all(s.quotes[0].found for s in report.sources)
    assert report.ok is True


def test_content_hash_stable():
    assert content_sha256(b"abc") == hashlib.sha256(b"abc").hexdigest()

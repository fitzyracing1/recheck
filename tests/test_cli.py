import json
from pathlib import Path

import httpx
import respx

from recheck.cli import format_table, load_inputs, main
from recheck.models import QuoteMatch, RecheckReport, SourceResult


def test_load_urls_with_quotes():
    sources = load_inputs(["https://example.com"], ["hello"])
    assert sources[0].url == "https://example.com"
    assert sources[0].quotes == ["hello"]


def test_load_json_file(tmp_path: Path):
    path = tmp_path / "sources.json"
    path.write_text(
        json.dumps(
            [
                {
                    "url": "https://example.com",
                    "quotes": ["already"],
                    "snapshot_hash": "abc",
                }
            ]
        ),
        encoding="utf-8",
    )
    sources = load_inputs([str(path)], ["extra"])
    assert sources[0].quotes == ["already", "extra"]
    assert sources[0].snapshot_hash == "abc"


def test_format_table_marks_quotes():
    report = RecheckReport(
        checked_at="2026-11-26T00:00:00Z",
        sources=[
            SourceResult(
                url="https://example.com",
                status="ok",
                http_status=200,
                content_hash="a" * 64,
                elapsed_ms=12,
                quotes=[
                    QuoteMatch(quote="VideoOpenWeight", found=True, method="exact", score=1.0),
                    QuoteMatch(quote="nope", found=False, method="fuzzy", score=0.12),
                ],
            )
        ],
    )
    text = format_table(report)
    assert "https://example.com" in text
    assert "ok" in text
    assert "✓ VideoOpenWeight" in text
    assert "✗ nope" in text
    assert "FAIL" in text


@respx.mock
def test_cli_json_output_and_exit_code(tmp_path: Path, capsys):
    respx.get("https://example.com/changelog").mock(
        return_value=httpx.Response(200, text="<p>VideoOpenWeight is 0.0</p>")
    )
    path = tmp_path / "in.json"
    path.write_text(
        json.dumps(
            [
                {
                    "url": "https://example.com/changelog",
                    "quotes": ["VideoOpenWeight", "definitely-not-on-the-page-xyz"],
                }
            ]
        ),
        encoding="utf-8",
    )
    code = main([str(path), "--json"])
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert code == 1
    assert payload["ok"] is False
    quotes = payload["sources"][0]["quotes"]
    assert quotes[0]["found"] is True
    assert quotes[1]["found"] is False

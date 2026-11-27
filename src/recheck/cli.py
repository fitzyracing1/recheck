from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Sequence, TextIO

from . import __version__
from .check import parse_sources, recheck_sources_sync
from .fetch import DEFAULT_TIMEOUT
from .match import DEFAULT_FUZZY_THRESHOLD
from .models import RecheckReport, SourceInput


def _looks_like_url(value: str) -> bool:
    lowered = value.lower()
    return lowered.startswith(("http://", "https://"))


def _load_json(text: str) -> Any:
    return json.loads(text)


def load_inputs(values: Sequence[str], quotes: Sequence[str]) -> list[SourceInput]:
    if not values:
        raise ValueError("provide a JSON file, '-' for stdin, or one or more URLs")

    # A single '-' or an existing file is treated as JSON input.
    if len(values) == 1 and (values[0] == "-" or Path(values[0]).is_file()):
        if values[0] == "-":
            raw_text = sys.stdin.read()
        else:
            raw_text = Path(values[0]).read_text(encoding="utf-8")
        raw = _load_json(raw_text)
        sources = parse_sources(raw)
        if quotes:
            for source in sources:
                source.quotes.extend(quotes)
        return sources

    # A single JSON literal (e.g. '[{"url":"..."}]' or '{"sources":[...]}').
    if len(values) == 1 and values[0].lstrip().startswith(("[", "{")):
        sources = parse_sources(_load_json(values[0]))
        if quotes:
            for source in sources:
                source.quotes.extend(quotes)
        return sources

    if all(_looks_like_url(v) for v in values):
        return [SourceInput(url=v, quotes=list(quotes)) for v in values]

    # If the path was typo'd, say so clearly instead of treating it as a URL.
    if len(values) == 1 and not _looks_like_url(values[0]):
        raise ValueError(
            f"not a URL or existing JSON file: {values[0]!r}"
        )
    raise ValueError("mix of URLs and non-URLs; pass only URLs or a single JSON file")


def format_table(report: RecheckReport) -> str:
    lines: list[str] = []
    if not report.sources:
        return "no sources"
    for source in report.sources:
        hash_bit = f"  hash={source.content_hash[:12]}…" if source.content_hash else ""
        http_bit = f"  HTTP {source.http_status}" if source.http_status is not None else ""
        time_bit = f"  {source.elapsed_ms}ms" if source.elapsed_ms is not None else ""
        snap = ""
        if source.snapshot_match is True:
            snap = "  snapshot=match"
        elif source.snapshot_match is False:
            snap = "  snapshot=mismatch"
        lines.append(
            f"{source.url}  {source.status}{http_bit}{time_bit}{hash_bit}{snap}"
        )
        if source.final_url and source.final_url != source.url:
            lines.append(f"  → {source.final_url}")
        if source.error:
            lines.append(f"  error: {source.error}")
        if not source.quotes:
            lines.append("  (no quotes to check)")
            continue
        for match in source.quotes:
            mark = "✓" if match.found else "✗"
            preview = match.quote.replace("\n", " ")
            if len(preview) > 80:
                preview = preview[:77] + "…"
            lines.append(
                f"  {mark} {preview}  {match.method}  {match.score:.2f}"
            )
    overall = "PASS" if report.ok else "FAIL"
    lines.append(f"\n{overall}  {len(report.sources)} source(s)  checked_at={report.checked_at}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="recheck",
        description=(
            "Re-fetch source URLs live and check that quoted claims still appear "
            "on the page. Flags stale, changed, blocked, or dead sources."
        ),
    )
    parser.add_argument(
        "sources",
        nargs="*",
        help="JSON file, JSON literal, '-' for stdin, or one or more URLs",
    )
    parser.add_argument(
        "-q",
        "--quote",
        action="append",
        default=[],
        help="Quote/claim to look for (repeatable). Added to every source.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print a machine-readable JSON report",
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=8,
        help="Max parallel fetches (default: 8)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        help=f"Per-request timeout in seconds (default: {DEFAULT_TIMEOUT:g})",
    )
    parser.add_argument(
        "--fuzzy-threshold",
        type=float,
        default=DEFAULT_FUZZY_THRESHOLD,
        help=f"Minimum fuzzy score to count as found (default: {DEFAULT_FUZZY_THRESHOLD})",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"recheck {__version__}",
    )
    return parser


def main(argv: Sequence[str] | None = None, out: TextIO | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    stream = out or sys.stdout
    try:
        sources = load_inputs(args.sources, args.quote)
    except ValueError as exc:
        parser.error(str(exc))
    except json.JSONDecodeError as exc:
        parser.error(f"invalid JSON: {exc}")

    report = recheck_sources_sync(
        sources,
        concurrency=args.concurrency,
        timeout=args.timeout,
        fuzzy_threshold=args.fuzzy_threshold,
    )
    if args.json:
        json.dump(report.to_dict(), stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    else:
        stream.write(format_table(report) + "\n")
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

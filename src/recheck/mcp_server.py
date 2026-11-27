"""Minimal stdio MCP server exposing the `recheck_sources` tool.

Speaks the MCP Streamable/stdio framing (Content-Length headers), so any
MCP client or bot can call it mid-answer without extra dependencies.
"""

from __future__ import annotations

import json
import sys
from typing import Any, BinaryIO, Optional

from . import __version__
from .check import parse_sources, recheck_sources_sync
from .fetch import DEFAULT_TIMEOUT
from .match import DEFAULT_FUZZY_THRESHOLD

PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "recheck"

TOOL_NAME = "recheck_sources"
TOOL_DESCRIPTION = (
    "Re-fetch source URLs live and check whether quoted claims still appear "
    "on the page. Flags stale, changed, blocked, or dead sources. "
    "Call this mid-answer after the model has read web pages."
)

TOOL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "sources": {
            "type": "array",
            "description": (
                "Sources the model used. Each item is a URL string or an object "
                "with url, optional quotes, optional snapshot_hash, and optional fetched_at."
            ),
            "items": {
                "oneOf": [
                    {"type": "string"},
                    {
                        "type": "object",
                        "properties": {
                            "url": {"type": "string"},
                            "quotes": {
                                "type": "array",
                                "items": {"type": "string"},
                            },
                            "snapshot_hash": {"type": "string"},
                            "fetched_at": {"type": "string"},
                        },
                        "required": ["url"],
                    },
                ]
            },
        },
        "concurrency": {"type": "integer", "default": 8},
        "timeout": {"type": "number", "default": DEFAULT_TIMEOUT},
        "fuzzy_threshold": {"type": "number", "default": DEFAULT_FUZZY_THRESHOLD},
    },
    "required": ["sources"],
}


def _read_message(stdin: BinaryIO) -> Optional[dict[str, Any]]:
    headers: dict[str, str] = {}
    while True:
        line = stdin.readline()
        if not line:
            return None
        if line in {b"\r\n", b"\n"}:
            break
        try:
            raw = line.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError(f"invalid header encoding: {exc}") from exc
        if ":" not in raw:
            raise ValueError(f"malformed header line: {raw!r}")
        key, value = raw.split(":", 1)
        headers[key.strip().lower()] = value.strip()

    length_s = headers.get("content-length")
    if length_s is None:
        raise ValueError("missing Content-Length header")
    try:
        length = int(length_s)
    except ValueError as exc:
        raise ValueError(f"invalid Content-Length: {length_s!r}") from exc
    body = stdin.read(length)
    if len(body) < length:
        return None
    return json.loads(body.decode("utf-8"))


def _write_message(stdout: BinaryIO, payload: dict[str, Any]) -> None:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    stdout.write(f"Content-Length: {len(data)}\r\n\r\n".encode("ascii") + data)
    stdout.flush()


def _result(id_: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": id_, "result": result}


def _error(id_: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}}


def handle_request(message: dict[str, Any]) -> dict[str, Any] | None:
    method = message.get("method")
    id_ = message.get("id")
    params = message.get("params") or {}

    # Notifications have no id and get no response.
    if id_ is None:
        return None

    if method == "initialize":
        client_version = params.get("protocolVersion") or PROTOCOL_VERSION
        return _result(
            id_,
            {
                "protocolVersion": client_version,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "version": __version__},
            },
        )

    if method == "ping":
        return _result(id_, {})

    if method == "tools/list":
        return _result(
            id_,
            {
                "tools": [
                    {
                        "name": TOOL_NAME,
                        "description": TOOL_DESCRIPTION,
                        "inputSchema": TOOL_SCHEMA,
                    }
                ]
            },
        )

    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if name != TOOL_NAME:
            return _result(
                id_,
                {
                    "content": [{"type": "text", "text": f"unknown tool: {name}"}],
                    "isError": True,
                },
            )
        try:
            sources = parse_sources(arguments.get("sources"))
            report = recheck_sources_sync(
                sources,
                concurrency=int(arguments.get("concurrency") or 8),
                timeout=float(arguments.get("timeout") or DEFAULT_TIMEOUT),
                fuzzy_threshold=float(
                    arguments.get("fuzzy_threshold") or DEFAULT_FUZZY_THRESHOLD
                ),
            )
        except Exception as exc:
            return _result(
                id_,
                {
                    "content": [{"type": "text", "text": f"recheck failed: {exc}"}],
                    "isError": True,
                },
            )
        text = json.dumps(report.to_dict(), indent=2, ensure_ascii=False)
        return _result(
            id_,
            {"content": [{"type": "text", "text": text}], "isError": False},
        )

    if method == "notifications/initialized":
        return None

    return _error(id_, -32601, f"method not found: {method}")


def serve(stdin: BinaryIO | None = None, stdout: BinaryIO | None = None) -> int:
    in_stream = stdin or sys.stdin.buffer
    out_stream = stdout or sys.stdout.buffer
    while True:
        try:
            message = _read_message(in_stream)
        except ValueError as exc:
            _write_message(out_stream, _error(None, -32700, str(exc)))
            continue
        if message is None:
            return 0
        try:
            response = handle_request(message)
        except Exception as exc:  # pragma: no cover
            _write_message(
                out_stream,
                _error(message.get("id"), -32603, f"internal error: {exc}"),
            )
            continue
        if response is not None:
            _write_message(out_stream, response)


def main() -> int:
    return serve()


if __name__ == "__main__":
    raise SystemExit(main())

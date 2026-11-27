from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal, Optional

SourceStatus = Literal["ok", "changed", "gone", "blocked", "timeout", "error"]
MatchMethod = Literal["exact", "compact", "fuzzy", "none"]


@dataclass
class SourceInput:
    url: str
    quotes: list[str] = field(default_factory=list)
    snapshot_hash: Optional[str] = None
    fetched_at: Optional[str] = None

    @classmethod
    def from_obj(cls, obj: Any) -> "SourceInput":
        if isinstance(obj, str):
            return cls(url=obj)
        if not isinstance(obj, dict):
            raise ValueError(f"source must be a URL string or object, got {type(obj).__name__}")
        url = obj.get("url") or obj.get("uri") or obj.get("href")
        if not url or not isinstance(url, str):
            raise ValueError("source is missing a 'url' string")
        quotes = obj.get("quotes") or obj.get("claims") or []
        if isinstance(quotes, str):
            quotes = [quotes]
        if not isinstance(quotes, list) or not all(isinstance(q, str) for q in quotes):
            raise ValueError("quotes must be a list of strings")
        snapshot = obj.get("snapshot_hash") or obj.get("content_hash") or obj.get("hash")
        if snapshot is not None and not isinstance(snapshot, str):
            raise ValueError("snapshot_hash must be a string")
        fetched_at = obj.get("fetched_at")
        if fetched_at is not None and not isinstance(fetched_at, str):
            fetched_at = str(fetched_at)
        return cls(
            url=url,
            quotes=list(quotes),
            snapshot_hash=snapshot,
            fetched_at=fetched_at,
        )


@dataclass
class QuoteMatch:
    quote: str
    found: bool
    method: MatchMethod
    score: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SourceResult:
    url: str
    status: SourceStatus
    http_status: Optional[int] = None
    final_url: Optional[str] = None
    content_hash: Optional[str] = None
    snapshot_hash: Optional[str] = None
    snapshot_match: Optional[bool] = None
    fetched_at: Optional[str] = None
    elapsed_ms: Optional[int] = None
    error: Optional[str] = None
    quotes: list[QuoteMatch] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        return data


@dataclass
class RecheckReport:
    checked_at: str
    sources: list[SourceResult]

    @property
    def ok(self) -> bool:
        return all(
            s.status == "ok" and all(q.found for q in s.quotes) for s in self.sources
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "checked_at": self.checked_at,
            "ok": self.ok,
            "sources": [s.to_dict() for s in self.sources],
        }

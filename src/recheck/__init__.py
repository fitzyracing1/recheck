"""Recheck: re-fetch source URLs live and verify quoted claims still appear."""

from .check import recheck_sources, recheck_sources_sync
from .models import QuoteMatch, RecheckReport, SourceInput, SourceResult

__version__ = "0.1.0"
__all__ = [
    "QuoteMatch",
    "RecheckReport",
    "SourceInput",
    "SourceResult",
    "recheck_sources",
    "recheck_sources_sync",
]

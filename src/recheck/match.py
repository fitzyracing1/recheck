from __future__ import annotations

from difflib import SequenceMatcher

from .models import QuoteMatch
from .normalize import compact, extract_text, normalize, strip_tags

DEFAULT_FUZZY_THRESHOLD = 0.8
# Cap fuzzy work so a huge page cannot stall a mid-answer recheck.
_MAX_FUZZY_WINDOWS = 4000


def _best_fuzzy_score(needle: str, haystack: str) -> float:
    if not needle or not haystack:
        return 0.0
    nlen = len(needle)
    if nlen > len(haystack):
        return SequenceMatcher(None, needle, haystack).ratio()

    # Prefer a slightly larger window so small insertions still score well.
    window = min(len(haystack), max(nlen, int(nlen * 1.15) + 2))
    span = len(haystack) - window + 1
    step = max(1, (span // _MAX_FUZZY_WINDOWS) + (1 if span > _MAX_FUZZY_WINDOWS else 0))
    if span <= 0:
        return SequenceMatcher(None, needle, haystack).ratio()

    best = 0.0
    matcher = SequenceMatcher()
    matcher.set_seq2(needle)
    for i in range(0, span, step):
        chunk = haystack[i : i + window]
        matcher.set_seq1(chunk)
        ratio = matcher.ratio()
        if ratio > best:
            best = ratio
            if best >= 0.99:
                return round(best, 4)
    return round(best, 4)


def match_quote(
    quote: str,
    body: str,
    *,
    fuzzy_threshold: float = DEFAULT_FUZZY_THRESHOLD,
) -> QuoteMatch:
    """See if `quote` appears in a live page body.

    Tries, in order:
      1. exact match on normalized (case/whitespace-collapsed) extracted text and markup
      2. compact alphanumeric match (ignores spaces and punctuation)
      3. fuzzy windowed similarity, reported even when it falls below the threshold
    """
    quote = quote or ""
    nq = normalize(quote)
    if not nq:
        return QuoteMatch(quote=quote, found=False, method="none", score=0.0)

    visible = extract_text(body)
    markup = strip_tags(body)
    haystacks = (normalize(visible), normalize(markup), normalize(body))

    for hay in haystacks:
        if nq in hay:
            return QuoteMatch(quote=quote, found=True, method="exact", score=1.0)

    cq = compact(quote)
    if cq and len(cq) >= 3:
        for hay in (visible, markup, body):
            if cq in compact(hay):
                return QuoteMatch(quote=quote, found=True, method="compact", score=1.0)

    best = 0.0
    for hay in haystacks:
        score = _best_fuzzy_score(nq, hay)
        if score > best:
            best = score
            if best >= 0.99:
                break

    found = best >= fuzzy_threshold
    return QuoteMatch(
        quote=quote,
        found=found,
        method="fuzzy" if best > 0 else "none",
        score=best,
    )

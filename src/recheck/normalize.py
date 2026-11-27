from __future__ import annotations

import re
from html.parser import HTMLParser

_WS = re.compile(r"\s+")
_NON_ALNUM = re.compile(r"[^a-z0-9]+")
_SKIP_TAGS = frozenset({"script", "style", "noscript", "template"})


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIP_TAGS:
            self._skip += 1
        elif tag in {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"}:
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP_TAGS and self._skip:
            self._skip -= 1
        elif tag in {"p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"}:
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def collapse_ws(text: str) -> str:
    return _WS.sub(" ", text).strip()


def normalize(text: str) -> str:
    """Lowercase and collapse whitespace for exact quote search."""
    return collapse_ws(text).lower()


def compact(text: str) -> str:
    """Alphanumeric-only form so 'Video Open Weight' matches 'VideoOpenWeight'."""
    return _NON_ALNUM.sub("", text.lower())


def extract_text(html_or_text: str) -> str:
    """Pull visible text from HTML; return the input unchanged if it is not HTML-like."""
    if "<" not in html_or_text or ">" not in html_or_text:
        return html_or_text
    parser = _TextExtractor()
    try:
        parser.feed(html_or_text)
        parser.close()
    except Exception:
        return html_or_text
    return collapse_ws("".join(parser.parts))


def strip_tags(html: str) -> str:
    """Replace tags with spaces, keeping script/style contents (useful for identifiers in markup)."""
    return collapse_ws(re.sub(r"<[^>]+>", " ", html))

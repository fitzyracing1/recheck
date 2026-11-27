from recheck.match import match_quote
from recheck.normalize import compact, extract_text, normalize


def test_normalize_collapses_case_and_whitespace():
    assert normalize("  Video\nOpen   Weight  ") == "video open weight"


def test_extract_text_drops_style_and_keeps_body(sample_html):
    text = extract_text(sample_html)
    assert "color:red" not in text
    assert "VideoOpenWeight" in text
    assert "Changelog" in text


def test_exact_match_ignores_case_and_whitespace(sample_html):
    result = match_quote("videoopenweight", sample_html)
    # compact will also catch this; prefer exact if the identifier is in the page
    # "videoopenweight" as normalized is one token, page has "videoopenweight" in code
    assert result.found is True
    assert result.score == 1.0
    assert result.method in {"exact", "compact"}


def test_exact_phrase(sample_html):
    result = match_quote("cut to 0 on Nov 5", sample_html)
    assert result.found is True
    assert result.method == "exact"
    assert result.score == 1.0


def test_compact_match_across_spacing(sample_html):
    result = match_quote("Video Open Weight", sample_html)
    assert result.found is True
    assert result.method == "compact"
    assert compact("Video Open Weight") in compact(sample_html)


def test_missing_quote_is_not_found(sample_html):
    result = match_quote("this-quote-is-definitely-not-here-xyz", sample_html)
    assert result.found is False
    assert result.score < 0.8
    assert result.method in {"fuzzy", "none"}


def test_fuzzy_near_miss_counts_as_found(sample_html):
    # One typo (not a substring) in a distinctive identifier should still clear the threshold.
    result = match_quote("VedeoOpenWeight", sample_html, fuzzy_threshold=0.8)
    assert result.method == "fuzzy"
    assert result.score >= 0.8
    assert result.found is True


def test_empty_quote_is_not_found(sample_html):
    result = match_quote("   ", sample_html)
    assert result.found is False
    assert result.method == "none"

"""Check what the model says against the source documents.

The model proposes; this module verifies. A citation is only marked verified when its quote is
actually found in the document, and a number is only marked verified when it appears in a
verified quote. Anything that fails is kept but flagged, and lowers confidence.
"""

from __future__ import annotations

import re
import unicodedata

from rapidfuzz import fuzz

from .documents import Document
from .schemas import Citation

MATCH_THRESHOLD = 88.0

# Curly quotes, dashes, minus sign, non-breaking space, bullets and table pipes.
_TRANS = {
    0x2018: "'", 0x2019: "'", 0x201C: '"', 0x201D: '"',
    0x2013: "-", 0x2014: "-", 0x2212: "-", 0x00A0: " ",
    ord("|"): " ", 0x2022: " ",
}


def normalize(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).translate(_TRANS)
    s = re.sub(r"\s+", " ", s)
    return s.strip().lower()


def _score_text(nq: str, text: str) -> float:
    nt = normalize(text)
    if not nq or not nt:
        return 0.0
    if nq in nt:
        return 100.0
    if len(nq) > len(nt) * 1.5:
        return fuzz.ratio(nq, nt)
    return fuzz.partial_ratio(nq, nt)


def _score(nq: str, chunk) -> float:
    s = _score_text(nq, chunk.text)
    if s < 100 and chunk.alt_text:
        s = max(s, _score_text(nq, chunk.alt_text))
    return s


def cite(doc: Document, loc: str | None, quote: str | None) -> Citation:
    """Build a citation and verify it. If the quote isn't at the given locator but is elsewhere
    in the same document, the locator is corrected and the correction noted."""
    quote = (quote or "").strip()
    hinted = doc.chunk(loc)
    nq = normalize(quote)
    best_chunk, best = hinted, 0.0
    if hinted is not None and nq:
        best = _score(nq, hinted)
    note = None
    if best < MATCH_THRESHOLD and nq:
        for c in doc.chunks:
            if c is hinted:
                continue
            s = _score(nq, c)
            if s > best:
                best_chunk, best = c, s
        if best >= MATCH_THRESHOLD and best_chunk is not hinted:
            note = f"Locator corrected from {loc!r} to {best_chunk.loc!r}"
    if best < MATCH_THRESHOLD:
        note = "Quote not found in the source document" if quote else "No quote given"
        best_chunk = hinted or best_chunk
    c = best_chunk
    return Citation(
        doc_id=doc.doc_id,
        file=doc.file,
        locator=(c.loc if c else (loc or "?")),
        page=c.page if c else None,
        sheet=c.sheet if c else None,
        row=c.row if c else None,
        quote=quote,
        verified=best >= MATCH_THRESHOLD,
        match_score=round(best, 1),
        note=note,
    )


# Digit groups of 2 or 3 after the first comma cover both 4,862,500 and Indian 4,52,30,000.
_NUM_RE = re.compile(
    r"(?<![\w,])(?<!\d\.)\(?-?\s?(\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d+(?:\.\d+)?)\)?\s?"
    r"(k|m|mm|mn|million|thousand|lakhs?|lacs?|crores?|cr)?(?![\w])",
    re.IGNORECASE,
)
_MULT = {"k": 1e3, "thousand": 1e3, "m": 1e6, "mm": 1e6, "mn": 1e6, "million": 1e6,
         "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5, "crore": 1e7, "crores": 1e7, "cr": 1e7}


def numbers_in(text: str) -> list[float]:
    """Every number in the text, plus its scaled value when followed by a multiplier word
    (4.5M, 3.2 crore). Handles 1,234,567.89 and Indian grouping 12,34,567."""
    out: list[float] = []
    for m in _NUM_RE.finditer(text or ""):
        try:
            v = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        mult = _MULT.get((m.group(2) or "").lower())
        if mult:
            out.append(v * mult)
        out.append(v)
    return out


def number_supported(value: float | None, citation: Citation | None) -> bool:
    """True when `value` appears in a verified quote (to within half a cent / 0.05%)."""
    if value is None or citation is None or not citation.verified:
        return False
    for n in numbers_in(citation.quote):
        if abs(n - value) <= max(0.005, abs(value) * 0.0005):
            return True
    return False


def unsupported_numbers(text: str, allowed: list[float], ignore_below: float = 31) -> list[float]:
    """Numbers in generated text that are not in `allowed` (to within 0.6%). Small numbers
    (counts, days, weeks) are ignored."""
    bad = []
    for n in numbers_in(text):
        if abs(n) < ignore_below:
            continue
        if any(abs(n - a) <= max(1.0, abs(a) * 0.006) for a in allowed):
            continue
        bad.append(n)
    return bad

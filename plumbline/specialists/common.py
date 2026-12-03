"""Helpers shared by the specialists."""

from __future__ import annotations

import asyncio
import re
import statistics
from datetime import date, timedelta

from pydantic import BaseModel, Field

from ..documents import Document, render_page_png
from ..llm import Gemini, Tracker
from ..schemas import Citation, Finding
from ..verify import cite, normalize


class Ev(BaseModel):
    """Evidence as the model returns it: a locator and a verbatim quote."""

    loc: str = Field(description='Locator from the [[...]] marker, e.g. "p2", "Bids!R7", "para5", "L3-6"')
    quote: str = Field(description="Short verbatim quote from that chunk")


def to_citation(doc: Document, ev: Ev | None) -> Citation | None:
    if ev is None or not (ev.quote or "").strip():
        return None
    return cite(doc, ev.loc, ev.quote)


class _PageText(BaseModel):
    text: str


async def ocr_scanned_pages(docs: list[Document], llm: Gemini, tracker: Tracker) -> None:
    """Transcribe pages that have no text layer, so they can be read and cited like any other."""
    jobs = []
    for doc in docs:
        for chunk in doc.chunks:
            if chunk.needs_ocr and not chunk.ocr and chunk.page:
                jobs.append((doc, chunk))
    if not jobs:
        return
    tracker.log(f"OCR: {len(jobs)} scanned page(s)")

    async def run(doc: Document, chunk):
        png = render_page_png(doc, chunk.page, dpi=170)
        out = await llm.structured(
            tracker,
            purpose=f"OCR {doc.file} p{chunk.page}",
            system="Transcribe the page image verbatim. Keep table rows on one line with ' | ' between cells. Do not summarize or correct anything.",
            prompt="Transcribe this page.",
            schema=_PageText,
            images=[(png, "image/png")],
        )
        chunk.text = chunk.alt_text = out.text
        chunk.ocr = True
        doc.warnings.append(f"Page {chunk.page} was read with OCR; quotes from it are checked against the OCR text")

    await asyncio.gather(*(run(d, c) for d, c in jobs))


def parse_date(s: str | None) -> date | None:
    if not s:
        return None
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def add_weeks(d: date, weeks: float) -> date:
    return d + timedelta(days=round(weeks * 7))


def median(values: list[float]) -> float | None:
    vals = [v for v in values if v is not None]
    return statistics.median(vals) if vals else None


def dedupe_findings(findings: list[Finding]) -> list[Finding]:
    """Merge findings that cite the same text, keeping the most severe."""
    order = {"critical": 0, "major": 1, "minor": 2, "info": 3}
    out: list[Finding] = []
    for f in sorted(findings, key=lambda x: order[x.severity]):
        keys = {(c.doc_id, c.locator, normalize(c.quote)[:60]) for c in f.citations if c.verified}
        dup = None
        for g in out:
            if g.category == f.category and normalize(g.title) == normalize(f.title):
                dup = g
                break
            # Conditions on different scope items are different issues even when they cite the same line
            # (one equipment line often covers several scope items).
            if "scope_condition" in (f.category, g.category):
                continue
            gkeys = {(c.doc_id, c.locator, normalize(c.quote)[:60]) for c in g.citations if c.verified}
            if keys and keys & gkeys:
                dup = g
                break
        if dup is None:
            out.append(f)
        elif normalize(f.title) != normalize(dup.title) and normalize(f.title) not in normalize(dup.detail):
            # keep what the merged finding said, so nothing is lost
            dup.detail = f"{dup.detail} Also: {f.title}."
    return out


_CURRENCY_ALIASES = {
    "$": "USD", "US$": "USD", "USD": "USD", "DOLLARS": "USD", "US DOLLARS": "USD",
    "RS": "INR", "RS.": "INR", "₹": "INR", "INR": "INR", "RUPEES": "INR", "RUPEE": "INR",
    "€": "EUR", "EUR": "EUR", "£": "GBP", "GBP": "GBP", "AED": "AED", "SGD": "SGD",
}


def norm_currency(c: str | None) -> str | None:
    """'Rs.', '₹', 'rupees' -> 'INR'; '$' -> 'USD'. Unknown values pass through upper-cased."""
    if not c or not c.strip():
        return None
    k = c.strip().upper()
    return _CURRENCY_ALIASES.get(k, _CURRENCY_ALIASES.get(k.rstrip("."), k))


def _indian_grouping(n: int) -> str:
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = ",".join([head[max(0, i - 2):i] for i in range(len(head), 0, -2)][::-1])
        s = f"{head},{tail}"
    return ("-" if n < 0 else "") + s


def fmt_money(v: float | None, currency: str = "USD") -> str:
    if v is None:
        return "n/a"
    cur = norm_currency(currency) or "USD"
    if cur == "INR":
        sign, a = ("-" if v < 0 else ""), abs(v)
        if abs(a - round(a)) < 0.005:
            return f"{sign}₹{_indian_grouping(round(a))}"
        return f"{sign}₹{_indian_grouping(int(a))}.{round(a % 1 * 100):02d}"
    sym = {"USD": "$", "EUR": "€", "GBP": "£"}.get(cur, f"{cur} ")
    return f"{sym}{v:,.0f}" if abs(v - round(v)) < 0.005 else f"{sym}{v:,.2f}"

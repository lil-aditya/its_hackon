"""Bid leveling specialist.

Lines up bids for one package on a common scope, catches exclusions and buried conditions,
prices the gaps from the other bids, checks every number against its source, and recommends an
award with the reasons and conditions an estimator would want to see.

Pipeline:
  1. scope      - read the RFQ / scope document (or derive a common scope from the bids)
  2. extract    - per bid: prices, line items, alternates, terms, exclusions (all cited)
  3. coverage   - per bid: how it covers each scope item (included / excluded / alternate ...)
  4. risk sweep - per bid: a second, skeptical read for clauses that shift cost or risk
  5. verify     - code checks every quote and number against the documents
  6. level      - code: arithmetic checks, gap pricing (median of the other bids), lead time vs ROS
  7. recommend  - code ranks and scores; the model only writes the narrative, and any number in it
                  that isn't in the computed facts is rejected
"""

from __future__ import annotations

import asyncio
import json
import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from ..documents import Document, load_documents
from ..llm import GROUNDING_RULES, Gemini, Tracker
from ..schemas import (
    BidLevelingReport,
    Citation,
    CommercialTerm,
    CoverageStatus,
    Finding,
    HumanReview,
    LeveledBid,
    LevelingAdjustment,
    LineItem,
    Recommendation,
    ScopeCoverage,
    ScopeItem,
    VerificationStats,
)
from ..verify import number_supported, unsupported_numbers
from .common import (
    Ev,
    add_weeks,
    dedupe_findings,
    fmt_money,
    median,
    norm_currency,
    ocr_scanned_pages,
    parse_date,
    to_citation,
)

SPECIALIST = "bid_leveling"

# --------------------------------------------------------------------------- model output schemas

ScopeCategory = Literal[
    "equipment", "service", "testing", "logistics", "documentation", "study", "spares", "training", "warranty", "other"
]
TermCategory = Literal[
    "validity", "escalation", "payment", "deposit", "freight", "tax", "warranty", "lead_time",
    "liability", "liquidated_damages", "shipping_point", "other",
]


class XScopeItem(BaseModel):
    scope_id: str = Field(description="Item number as written in the RFQ (e.g. 'S-03'); if none, number them S-01, S-02 ...")
    description: str
    category: ScopeCategory
    quantity: str | None
    evidence: Ev


class XRequirement(BaseModel):
    category: TermCategory
    text: str = Field(description="The requirement, briefly, in the RFQ's own words")
    number: float | None = Field(description="Key number if any, e.g. 90 for '90 days'")
    unit: str | None
    evidence: Ev


class XScope(BaseModel):
    package: str | None
    currency: str | None
    required_on_site: str | None = Field(description="Required on-site / delivery date, YYYY-MM-DD, if stated")
    anticipated_award: str | None = Field(description="Anticipated award / PO date, YYYY-MM-DD, if stated")
    drawing_review_weeks: float | None = Field(description="Weeks the buyer takes to return submittal drawings, if stated")
    items: list[XScopeItem]
    commercial_requirements: list[XRequirement]


class XLine(BaseModel):
    description: str
    quantity: float | None
    unit: str | None
    unit_price: float | None
    amount: float | None = Field(description="Extended amount as written; null if the line says Included / no charge")
    included_no_charge: bool
    evidence: Ev


class XTerm(BaseModel):
    category: TermCategory
    text: str = Field(description="Short summary of the term")
    number: float | None = Field(description="Key number, e.g. 30 for 'valid for 30 days', 12 for '12 months'")
    unit: str | None = Field(description="Unit of `number`, e.g. days, months, weeks, percent")
    evidence: Ev


class XStatement(BaseModel):
    text: str
    evidence: Ev


class XBid(BaseModel):
    vendor_name: str
    proposal_ref: str | None
    bid_date: str | None
    currency: str | None
    base_bid_total: float | None = Field(description="Total base bid price as stated by the vendor; null if no total is stated")
    base_bid_evidence: Ev | None
    line_items: list[XLine] = Field(description="Base-bid breakdown lines. Do not include total or subtotal rows.")
    alternates: list[XLine] = Field(description="Alternates / options / adds priced separately, NOT in the base bid")
    lead_time_weeks_min: float | None
    lead_time_weeks_max: float | None
    lead_time_basis: Literal["ARO", "after_approved_drawings", "after_release", "unspecified"] | None
    drawings_submitted_weeks_after_order: float | None
    lead_time_evidence: Ev | None
    terms: list[XTerm]
    exclusions: list[XStatement]
    qualifications: list[XStatement]


class XCoverage(BaseModel):
    scope_id: str
    status: Literal["included", "included_with_conditions", "excluded", "not_addressed", "alternate", "allowance"]
    price: float | None = Field(description="This bid's separate price for this scope item, if one line prices it on its own; else null")
    reasoning: str = Field(description="One sentence: why this status")
    confidence: float = Field(description="0-1: how sure you are of the status")
    evidence: list[Ev]


class XCoverageList(BaseModel):
    coverage: list[XCoverage]


class XRisk(BaseModel):
    category: Literal[
        "escalation", "validity", "freight", "payment", "deposit", "warranty", "lead_time", "scope_gap",
        "technical_deviation", "liability", "testing", "tax", "other",
    ]
    severity: Literal["critical", "major", "minor"]
    title: str = Field(description="Short headline, e.g. 'Uncapped metals escalation'")
    detail: str = Field(description="What the clause does and why it matters to the buyer, 1-2 sentences, no invented numbers")
    evidence: Ev
    confidence: float


class XRiskList(BaseModel):
    risks: list[XRisk]


class XClarification(BaseModel):
    bid_id: str
    questions: list[str]


class XNarrative(BaseModel):
    rationale: list[str] = Field(description="3-6 bullets explaining the recommendation")
    conditions_before_award: list[str] = Field(description="What must be resolved with the recommended vendor before award")
    clarifications: list[XClarification] = Field(description="Questions to send each vendor")


# --------------------------------------------------------------------------- prompts

SYSTEM_ESTIMATOR = (
    "You are a senior construction procurement estimator for data center and commercial projects. "
    "You read bids and RFQs line by line and you never assume.\n" + GROUNDING_RULES
)

SCOPE_PROMPT = """Read this RFQ / scope document for the package and extract:
- every scope-of-supply item the bidders must price (keep the RFQ's item numbers);
- the commercial requirements (bid validity, escalation, payment/deposits, freight, tax, warranty, lead time / required dates);
- the required on-site date, the anticipated award date and the drawing review period, if stated.

{doc}
"""

DERIVE_SCOPE_PROMPT = """There is no RFQ. Build a common scope list that covers everything the bids below price or exclude,
so the bids can be compared item by item. Merge items that are the same thing described differently.
Number the items S-01, S-02, ... and cite where the item appears in one of the bids.
Set package to a short name for what is being bought, as the bids describe it (for example their subject line).
Leave commercial_requirements empty and the dates null.

{docs}
"""

EXTRACT_PROMPT = """Package: {package}

Extract this vendor's bid. Read every page, including notes, footnotes, clarifications and terms and conditions.
- base_bid_total: the lump-sum base bid as stated by the vendor (not alternates). Null if the bid never states a total.
- line_items: every line of the base-bid breakdown, including lines marked "Included" (amount null, included_no_charge true).
  Prices given in running text count as line items too. Skip total / subtotal rows.
- alternates: separately priced adds, deducts or options that are NOT part of the base bid.
- exclusions: every statement that something is not included, "by others", "not included", or only available at extra cost.
- qualifications: conditions or limits that narrow the scope (limited hours, different protocol, shipping point, etc.).
- terms: validity, escalation / price adjustment, payment, deposits, freight, tax, warranty, lead time, liability, liquidated damages.
- lead time: weeks min/max, and whether it runs from order (ARO) or from approved drawings.

{doc}
"""

COVERAGE_PROMPT = """Package: {package}

RFQ scope items:
{scope}

What this bid says (extracted, with locators):
{extracted}

Full bid text:
{doc}

For EVERY scope item above, decide how this bid covers it:
- included: the base bid clearly includes it (a line item, the description of a priced line, or a blanket statement such as
  "includes all items in Section 2 except as noted" when no exclusion touches the item).
- included_with_conditions: included but limited or different from what the RFQ asks (fewer hours, other protocol, shorter warranty...).
- excluded: explicitly not included, "by others", or only offered at extra cost such as a day rate.
- alternate: offered only as a separately priced alternate, not in the base bid.
- allowance: carried as an allowance amount.
- not_addressed: the bid says nothing about it and has no blanket inclusion statement. Do not infer inclusion from the RFQ's own rules.
Equipment priced "per" a drawing or spec reference (e.g. "switchgear lineup per E-601") covers the components that are built into
that equipment, such as its breakers, trip units, meters and surge devices, unless the bid excludes or qualifies them. Mark such
components included_with_conditions, cite the priced line, and note "included by reference to <reference>; confirm". Separate
services, studies, spares, testing, freight and training are never covered this way.
price: this bid's own price for the item when a single line prices it (for alternates, the alternate price). When one line bundles
several scope items (e.g. "lineups incl. breakers, metering and SPD"), put the line's price on the main equipment item only and
null on the bundled ones. Never split or estimate prices.
Give evidence for every status, including the blanket statement or exclusion you relied on. For not_addressed, evidence may be empty.
"""

RISK_PROMPT = """Package: {package}

The buyer's RFQ requirements:
{requirements}

You are the skeptical second reviewer. Read this bid again, especially fine print, notes and terms and conditions, and list every
clause that shifts cost, schedule or risk to the buyer or departs from the RFQ requirements above. Examples: price adjustment /
escalation, short validity, freight or shipping-point terms, deposits or progress payments, warranty shortfalls, technical
deviations from the specified equipment, limits on testing, training or services, liability caps, refusal of liquidated damages.
Severity: critical = uncapped cost exposure, or the bid cannot be awarded as specified; major = material deviation that must be
negotiated before award; minor = worth a clarification. Do not report something just because it matches the RFQ.

{doc}
"""

SYSTEM_WRITER = (
    "You are a senior construction procurement estimator writing for a procurement manager. Write plain, short "
    "sentences. Never include locators, brackets, field names, JSON keys or quoted fact snippets in your sentences. "
    "Use only the facts you are given."
)

# leftovers a model sometimes copies from the facts: "[[bids!4]]", "'Leveled total: 4769000.0'" at the start of a line
_REF_RE = re.compile(r"\[\[[^\]]*\]\]\s*")
_LEAD_SNIPPET_RE = re.compile(r"^\s*(?:'[^']{1,120}'|\"[^\"]{1,120}\")\s*[:\-–—]?\s*")


def _tidy_sentence(s: str) -> str:
    s = _REF_RE.sub("", s or "")
    s = _LEAD_SNIPPET_RE.sub("", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s[:1].upper() + s[1:] if s else s


NARRATIVE_PROMPT = """You are writing the award recommendation section of a bid leveling report for a procurement manager.
All numbers have already been computed and checked by code. Use ONLY these facts; do not introduce any number, vendor,
product or date that is not in them. Refer to bids by vendor name.

FACTS (JSON):
{facts}

Write:
- rationale: 3-6 short bullets explaining the recommendation (or why no award can be recommended yet), comparing leveled totals,
  not base bids, and naming the risks that changed the ranking.
- conditions_before_award: concrete items to resolve with the recommended vendor before issuing the PO.
- clarifications: for every bid, 1-4 specific questions to send that vendor (use the bid_id given in the facts).
"""


# --------------------------------------------------------------------------- public entry point


async def level_bids(
    bid_files: list,
    scope_file=None,
    package: str | None = None,
    llm: Gemini | None = None,
    as_of: date | None = None,
    tracker: Tracker | None = None,
) -> BidLevelingReport:
    """Level a set of bids. `bid_files` / `scope_file` are paths or (filename, bytes) pairs."""
    llm = llm or Gemini()
    tracker = tracker or Tracker(SPECIALIST)
    sources = list(bid_files) + ([scope_file] if scope_file is not None else [])
    docs = load_documents(sources)
    bid_docs = docs[: len(bid_files)]
    scope_doc = docs[len(bid_files)] if scope_file is not None else None
    tracker.log(f"Loaded {len(bid_docs)} bid(s)" + (f" and scope document {scope_doc.file}" if scope_doc else " (no RFQ: scope will be derived from the bids)"))
    await ocr_scanned_pages(docs, llm, tracker)

    # 1. scope
    if scope_doc is not None:
        xscope = await llm.structured(
            tracker, purpose="Read RFQ scope", system=SYSTEM_ESTIMATOR,
            prompt=SCOPE_PROMPT.format(doc=scope_doc.to_prompt()), schema=XScope,
        )
        scope_src_doc = scope_doc
    else:
        xscope = await llm.structured(
            tracker, purpose="Derive common scope", system=SYSTEM_ESTIMATOR,
            prompt=DERIVE_SCOPE_PROMPT.format(docs="\n\n".join(d.to_prompt() for d in bid_docs)), schema=XScope,
        )
        scope_src_doc = None
    package = (
        package
        or (xscope.package or "").strip()
        or next((it.description[:70] for it in xscope.items if it.category == "equipment"), None)
        or "Unnamed package"
    )
    scope = _build_scope(xscope, scope_src_doc, bid_docs)
    tracker.log(f"Scope: {len(scope)} item(s) for '{package}'")

    # 2-4. per-bid model work, bids in parallel
    scope_text = "\n".join(f"- {s.scope_id} [{s.category}] {s.description}" + (f" (qty {s.quantity})" if s.quantity else "") for s in scope)
    req_text = "\n".join(f"- [{r.category}] {r.text}" for r in xscope.commercial_requirements) or "- (no RFQ provided)"

    async def per_bid(doc: Document):
        x = await llm.structured(
            tracker, purpose=f"Extract bid {doc.file}", system=SYSTEM_ESTIMATOR,
            prompt=EXTRACT_PROMPT.format(package=package, doc=doc.to_prompt()), schema=XBid,
        )
        extracted = x.model_dump_json(include={"base_bid_total", "line_items", "alternates", "exclusions", "qualifications"})
        cov, risk = await asyncio.gather(
            llm.structured(
                tracker, purpose=f"Map scope coverage {doc.file}", system=SYSTEM_ESTIMATOR,
                prompt=COVERAGE_PROMPT.format(package=package, scope=scope_text, extracted=extracted, doc=doc.to_prompt()),
                schema=XCoverageList,
            ),
            llm.structured(
                tracker, purpose=f"Risk sweep {doc.file}", system=SYSTEM_ESTIMATOR,
                prompt=RISK_PROMPT.format(package=package, requirements=req_text, doc=doc.to_prompt()),
                schema=XRiskList,
            ),
        )
        return x, cov, risk

    results = await asyncio.gather(*(per_bid(d) for d in bid_docs))

    # 5. verify + build bids
    currency = norm_currency(xscope.currency) or next((norm_currency(r[0].currency) for r in results if norm_currency(r[0].currency)), None) or "USD"
    bids = [_build_bid(doc, x, cov, risk, scope, currency) for doc, (x, cov, risk) in zip(bid_docs, results)]
    tracker.log("Verified every quote and number against the source documents")

    # 6. level
    ros = parse_date(xscope.required_on_site)
    award = parse_date(xscope.anticipated_award) or as_of
    validity_req = next((r.number for r in xscope.commercial_requirements if r.category == "validity" and r.number), None)
    validity_req_cit = next((to_citation(scope_doc, r.evidence) for r in xscope.commercial_requirements if r.category == "validity" and scope_doc), None)
    pay_req = next((r for r in xscope.commercial_requirements if r.category in ("deposit", "payment")), None)
    pay_req_cit = to_citation(scope_doc, pay_req.evidence) if (pay_req and scope_doc) else None
    _level(bids, scope)
    for b, (doc, (x, _, _)) in zip(bids, zip(bid_docs, results)):
        _schedule_checks(b, x, doc, ros, award, xscope.drawing_review_weeks)
        _validity_check(b, validity_req, validity_req_cit)
        _advance_payment_check(b, pay_req_cit)
        b.findings = dedupe_findings(b.findings)
        b.confidence = _bid_confidence(b)
    tracker.log("Leveled totals: " + "; ".join(f"{b.vendor} {fmt_money(b.leveled_total, currency)}" for b in bids))

    # 7. recommend
    rec = _recommend(bids)
    await _narrate(rec, bids, scope, currency, llm, tracker)
    tracker.log(f"Recommendation: {rec.recommended_vendor or 'none'} (confidence {rec.confidence:.2f}, human review {'required' if rec.human_review.required else 'not required'})")

    report = BidLevelingReport(
        package=package,
        currency=currency,
        required_on_site=ros,
        scope_source="rfq" if scope_doc is not None else "derived_from_bids",
        scope=scope,
        bids=bids,
        recommendation=rec,
        run=tracker.run_info([d.info() for d in docs]),
    )
    # 8. stress test (code only): does the award survive the numbers we had to estimate?
    from .award_stress import stress_test

    report.stress_test = stress_test(report)
    tracker.log(f"Stress test: {report.stress_test.verdict}")
    report.run.steps = list(tracker.steps)
    return report


# --------------------------------------------------------------------------- building blocks


def _build_scope(x: XScope, scope_doc: Document | None, bid_docs: list[Document]) -> list[ScopeItem]:
    items: list[ScopeItem] = []
    seen: set[str] = set()
    for it in x.items:
        sid = it.scope_id.strip() or f"S-{len(items) + 1:02d}"
        if sid in seen:
            sid = f"{sid}-{len(items) + 1}"
        seen.add(sid)
        cit = None
        if scope_doc is not None:
            cit = to_citation(scope_doc, it.evidence)
        else:
            for d in bid_docs:
                c = to_citation(d, it.evidence)
                if c and c.verified:
                    cit = c
                    break
        items.append(ScopeItem(scope_id=sid, description=it.description, category=it.category, quantity=it.quantity, citation=cit))
    return items


_TOTAL_RE = re.compile(r"^\s*(grand\s+)?(sub)?total\b|^\s*total\s+base\s+bid|^\s*base\s+bid\s+total", re.IGNORECASE)


def _build_bid(doc: Document, x: XBid, cov: XCoverageList, risk: XRiskList, scope: list[ScopeItem], currency: str) -> LeveledBid:
    stats = VerificationStats()

    def track(c: Citation | None) -> Citation | None:
        if c is not None:
            stats.quotes_total += 1
            stats.quotes_verified += int(c.verified)
        return c

    def track_num(value: float | None, c: Citation | None) -> bool:
        if value is None:
            return False
        ok = number_supported(value, c)
        stats.numbers_total += 1
        stats.numbers_verified += int(ok)
        return ok

    base_cit = track(to_citation(doc, x.base_bid_evidence))
    base_ok = track_num(x.base_bid_total, base_cit)

    lines: list[LineItem] = []
    for ln in x.line_items:
        if _TOTAL_RE.search(ln.description):
            continue
        c = track(to_citation(doc, ln.evidence))
        ok = track_num(ln.amount, c)
        lines.append(LineItem(description=ln.description, quantity=ln.quantity, unit=ln.unit, unit_price=ln.unit_price,
                              amount=ln.amount, citation=c, amount_verified=ok))
    amounts = [ln.amount for ln in lines if ln.amount is not None]
    line_sum = round(sum(amounts), 2) if amounts else None

    findings: list[Finding] = []
    # unverified base bid is a real problem: it is the number everything else hangs on
    if x.base_bid_total is not None and not base_ok:
        findings.append(Finding(severity="major", category="verification", title="Base bid could not be verified in the document",
                                detail=f"The extracted base bid {fmt_money(x.base_bid_total, currency)} was not found in a verified quote. Check it by hand.",
                                citations=[base_cit] if base_cit else [], confidence=0.6))

    for ln in lines:
        if ln.quantity and ln.unit_price and ln.amount and abs(ln.quantity * ln.unit_price - ln.amount) > max(1.0, ln.amount * 0.001):
            findings.append(Finding(severity="major", category="arithmetic", title="Line extension does not match quantity x unit price",
                                    detail=f"'{ln.description}': {ln.quantity:g} x {fmt_money(ln.unit_price, currency)} = "
                                           f"{fmt_money(ln.quantity * ln.unit_price, currency)}, but the line shows {fmt_money(ln.amount, currency)}.",
                                    citations=[ln.citation] if ln.citation else [], confidence=0.9))

    terms = [CommercialTerm(category=t.category, text=t.text, days=_to_days(t.number, t.unit), citation=track(to_citation(doc, t.evidence))) for t in x.terms]
    exclusions = [CommercialTerm(category="exclusion", text=e.text, citation=track(to_citation(doc, e.evidence))) for e in x.exclusions]
    exclusions += [CommercialTerm(category="qualification", text=q.text, citation=track(to_citation(doc, q.evidence))) for q in x.qualifications]

    scope_ids = {s.scope_id for s in scope}
    coverage: list[ScopeCoverage] = []
    seen: set[str] = set()
    for cv in cov.coverage:
        if cv.scope_id not in scope_ids or cv.scope_id in seen:
            continue
        seen.add(cv.scope_id)
        cits = [c for c in (track(to_citation(doc, e)) for e in cv.evidence) if c is not None]
        price = cv.price
        if price is not None:
            stats.numbers_total += 1
            if any(number_supported(price, c) for c in cits):
                stats.numbers_verified += 1
            else:
                price = None  # a price we cannot find in the bid is not used for leveling
        conf = max(0.0, min(1.0, cv.confidence))
        if cv.status != "not_addressed" and cits and not any(c.verified for c in cits):
            conf *= 0.5
        coverage.append(ScopeCoverage(scope_id=cv.scope_id, status=CoverageStatus(cv.status), price=price, note=cv.reasoning,
                                      confidence=round(conf, 2), citations=cits))
    for s in scope:
        if s.scope_id not in seen:
            coverage.append(ScopeCoverage(scope_id=s.scope_id, status=CoverageStatus.not_addressed, note="Not assessed by the model; treated as not addressed",
                                          confidence=0.3))
    order = {s.scope_id: i for i, s in enumerate(scope)}
    coverage.sort(key=lambda c: order.get(c.scope_id, 999))

    for r in risk.risks:
        c = track(to_citation(doc, r.evidence))
        conf = max(0.0, min(1.0, r.confidence)) * (1.0 if (c and c.verified) else 0.4)
        sev = r.severity if (c and c.verified) else "minor"  # an unverifiable claim can't drive the decision
        findings.append(Finding(severity=sev, category=r.category, title=r.title, detail=r.detail,
                                citations=[c] if c else [], confidence=round(conf, 2)))

    lt_cit = track(to_citation(doc, x.lead_time_evidence))
    return LeveledBid(
        bid_id=doc.doc_id,
        vendor=x.vendor_name.strip() or doc.file,
        file=doc.file,
        currency=norm_currency(x.currency) or currency,
        base_bid=x.base_bid_total if x.base_bid_total is not None else line_sum,
        base_bid_citation=base_cit,
        base_bid_verified=base_ok,
        line_items=lines,
        line_items_sum=line_sum,
        coverage=coverage,
        lead_time_weeks_min=x.lead_time_weeks_min,
        lead_time_weeks_max=x.lead_time_weeks_max if x.lead_time_weeks_max is not None else x.lead_time_weeks_min,
        lead_time_citation=lt_cit,
        terms=terms,
        exclusions=exclusions,
        findings=findings,
        verification=stats,
    )


def _to_days(number: float | None, unit: str | None) -> int | None:
    if number is None or not unit:
        return None
    u = unit.lower()
    if u.startswith("day"):
        return int(number)
    if u.startswith("week"):
        return int(number * 7)
    if u.startswith("month"):
        return int(number * 30.4)
    if u.startswith("year"):
        return int(number * 365)
    return None


UNPLUGGABLE = {"warranty"}


def _level(bids: list[LeveledBid], scope: list[ScopeItem]) -> None:
    """Price every gap from the other bids' own prices for the same scope item."""
    priced: dict[str, list[tuple[float, LeveledBid, ScopeCoverage]]] = {}
    for b in bids:
        for cv in b.coverage:
            if cv.price is not None and cv.status in (CoverageStatus.included, CoverageStatus.included_with_conditions, CoverageStatus.alternate):
                priced.setdefault(cv.scope_id, []).append((cv.price, b, cv))
    cat = {s.scope_id: s.category for s in scope}
    desc = {s.scope_id: s.description for s in scope}

    for b in bids:
        adjustments: list[LevelingAdjustment] = []
        # arithmetic: if the line items add up to more than the stated total, level at the higher number
        if b.base_bid is not None and b.line_items_sum is not None and abs(b.line_items_sum - b.base_bid) > max(1.0, b.base_bid * 0.001):
            diff = round(b.line_items_sum - b.base_bid, 2)
            cits = [c for c in [b.base_bid_citation] if c]
            b.findings.append(Finding(
                severity="major", category="arithmetic", title="Line items do not add up to the stated total",
                detail=f"The breakdown adds up to {fmt_money(b.line_items_sum, b.currency)} but the stated total is "
                       f"{fmt_money(b.base_bid, b.currency)} (difference {fmt_money(abs(diff), b.currency)}). Confirm which governs.",
                citations=cits, confidence=0.95 if b.base_bid_verified else 0.7))
            if diff > 0:
                adjustments.append(LevelingAdjustment(scope_id=None, kind="arithmetic_correction", amount=diff,
                                                      basis="Leveled at the higher line-item sum until the vendor confirms which figure governs",
                                                      citations=cits))
        for cv in b.coverage:
            sid = cv.scope_id
            if cv.status == CoverageStatus.alternate:
                adjustments.append(LevelingAdjustment(
                    scope_id=sid, kind="add_alternate", amount=cv.price,
                    basis=(f"Required scope offered only as an alternate; alternate price added" if cv.price is not None
                           else "Required scope offered only as an alternate, without a price we could verify"),
                    citations=cv.citations))
            elif cv.status in (CoverageStatus.excluded, CoverageStatus.not_addressed):
                if cat.get(sid) in UNPLUGGABLE:
                    continue
                others = [(p, ob, ocv) for (p, ob, ocv) in priced.get(sid, []) if ob is not b]
                plug = median([p for p, _, _ in others])
                status_word = "excluded" if cv.status == CoverageStatus.excluded else "not addressed"
                if plug is not None:
                    basis = (f"{sid} {status_word}; plugged at the median of {len(others)} other bid(s): "
                             + ", ".join(f"{ob.vendor} {fmt_money(p, b.currency)}" for p, ob, _ in others))
                    cits = cv.citations + [c for _, _, ocv in others for c in ocv.citations[:1]]
                else:
                    basis = f"{sid} {status_word}; no other bid prices it separately, so an estimator must supply a value"
                    cits = cv.citations
                adjustments.append(LevelingAdjustment(scope_id=sid, kind="plug_missing_scope",
                                                      amount=round(plug, 2) if plug is not None else None, basis=basis, citations=cits))
                if plug is None:
                    b.unpriced_scope_ids.append(sid)
            elif cv.status == CoverageStatus.included_with_conditions:
                b.findings.append(Finding(severity="minor", category="scope_condition", title=f"{sid} included with conditions",
                                          detail=f"{desc.get(sid, sid)}: {cv.note}", citations=cv.citations, confidence=cv.confidence))
        b.adjustments = adjustments
        if b.base_bid is not None:
            b.leveled_total = round(b.base_bid + sum(a.amount for a in adjustments if a.amount is not None), 2)
        b.leveled_total_complete = not b.unpriced_scope_ids and b.base_bid is not None
        if b.unpriced_scope_ids:
            b.findings.append(Finding(severity="major", category="scope_gap", title="Scope gap that cannot be priced from the bids",
                                      detail=f"No price available for {', '.join(b.unpriced_scope_ids)}; the leveled total is a lower bound.",
                                      citations=[], confidence=0.9))


def _schedule_checks(b: LeveledBid, x: XBid, doc: Document, ros: date | None, award: date | None, review_weeks: float | None) -> None:
    if ros is None or award is None or b.lead_time_weeks_max is None:
        return
    extra = 0.0
    basis_note = "after receipt of order"
    if x.lead_time_basis == "after_approved_drawings":
        extra = (x.drawings_submitted_weeks_after_order or 0) + (review_weeks or 0)
        basis_note = (f"after approved drawings (drawings at {x.drawings_submitted_weeks_after_order or 0:g} wk + "
                      f"{review_weeks or 0:g} wk review = +{extra:g} wk)")
    lo = add_weeks(award, (b.lead_time_weeks_min or b.lead_time_weeks_max) + extra)
    hi = add_weeks(award, b.lead_time_weeks_max + extra)
    slack_best = (ros - lo).days
    slack_worst = (ros - hi).days
    cits = [c for c in [b.lead_time_citation] if c]
    span = f"{b.lead_time_weeks_min or b.lead_time_weeks_max:g}-{b.lead_time_weeks_max:g} weeks {basis_note}"
    if slack_best < 0:
        sev, title = "critical", "Lead time misses the required on-site date"
        detail = f"{span} puts delivery at {lo.isoformat()} to {hi.isoformat()} against a required on-site date of {ros.isoformat()}: {-slack_best} to {-slack_worst} days late even if awarded on {award.isoformat()}."
    elif slack_worst < 0:
        sev, title = "major", "Lead time may miss the required on-site date"
        detail = f"{span} puts delivery at {lo.isoformat()} to {hi.isoformat()} against {ros.isoformat()}: on time only at the short end; up to {-slack_worst} days late."
    elif slack_worst < 14:
        sev, title = "minor", "No schedule float on delivery"
        detail = f"{span} puts delivery at {lo.isoformat()} to {hi.isoformat()}, leaving {slack_worst} days of float before {ros.isoformat()}."
    else:
        return
    b.findings.append(Finding(severity=sev, category="lead_time", title=title, detail=detail, citations=cits,
                              confidence=0.9 if (cits and cits[0].verified) else 0.6))
    # the model's own lead-time finding is now redundant
    b.findings = [f for f in b.findings if not (f.category == "lead_time" and f.title != title)]


def _validity_check(b: LeveledBid, required_days: float | None, req_cit: Citation | None) -> None:
    if not required_days:
        return
    v = next((t for t in b.terms if t.category == "validity" and t.days), None)
    if v and v.days < required_days:
        b.findings = [f for f in b.findings if f.category != "validity"]
        b.findings.append(Finding(severity="major", category="validity", title="Bid validity shorter than the RFQ requires",
                                  detail=f"Valid {v.days} days; the RFQ requires {required_days:g} days. The price may lapse before award.",
                                  citations=[c for c in [v.citation, req_cit] if c], confidence=0.9 if (v.citation and v.citation.verified) else 0.6))


_ADVANCE_RE = re.compile(
    r"(\d{1,2}(?:\.\d+)?)\s*%\s*(?:of\s+(?:the\s+)?(?:order|contract|po)\s+value\s+)?"
    r"(?:as\s+(?:an?\s+)?)?(advance|deposit|down\s*payment|mobili[sz]ation|with\s+(?:the\s+)?(?:po|order|purchase\s+order))"
    r"|(advance|deposit|down\s*payment)\D{0,30}?(\d{1,2}(?:\.\d+)?)\s*%",
    re.IGNORECASE,
)
_SECURED_RE = re.compile(r"bank\s+guarantee|\bABG\b|\bBG\b|letter\s+of\s+credit|escrow|refund\s+guarantee", re.IGNORECASE)


def _advance_payment_check(b: LeveledBid, rfq_cit: Citation | None) -> None:
    """Money paid before anything is delivered is the buyer's exposure if the vendor fails. Read the percentage
    from the verified quote (not from the model), and skip advances secured by a bank guarantee."""
    if any(f.category in ("payment", "deposit") for f in b.findings):
        return
    for t in b.terms:
        c = t.citation
        if t.category not in ("payment", "deposit") or not (c and c.verified):
            continue
        m = _ADVANCE_RE.search(c.quote)
        if not m or _SECURED_RE.search(c.quote):
            continue
        pct = float(m.group(1) or m.group(4))
        if pct < 10:
            continue
        amount = f" (about {fmt_money(b.base_bid * pct / 100, b.currency)})" if b.base_bid else ""
        b.findings.append(Finding(
            severity="major" if (pct >= 20 or rfq_cit) else "minor", category="payment",
            title=f"{pct:g}% paid in advance, unsecured",
            detail=f"The buyer pays {pct:g}% of the order{amount} before any equipment is delivered, with no bank guarantee "
                   "stated. Ask for an advance-payment bank guarantee or a lower advance."
                   + (" The RFQ's payment terms do not allow this." if rfq_cit else ""),
            citations=[x for x in (c, rfq_cit) if x], confidence=0.9))
        return


def _bid_confidence(b: LeveledBid) -> float:
    cov = [c.confidence for c in b.coverage] or [0.5]
    score = 0.95 * b.verification.rate * (sum(cov) / len(cov))
    if not b.base_bid_verified:
        score *= 0.7
    return round(max(0.0, min(1.0, score)), 2)


def _recommend(bids: list[LeveledBid]) -> Recommendation:
    def key(b: LeveledBid):
        return (b.leveled_total is None, b.leveled_total or 0)

    ranked = sorted(bids, key=key)
    for i, b in enumerate(ranked, start=1):
        b.rank = i
    eligible = [b for b in ranked if b.leveled_total is not None and not any(f.severity == "critical" for f in b.findings)]
    reasons: list[str] = []
    if not eligible:
        return Recommendation(recommended_bid_id=None, recommended_vendor=None, confidence=0.0,
                              human_review=HumanReview(required=True, reasons=["Every bid has a critical issue or no verifiable price"]))
    rec = eligible[0]
    runner = eligible[1] if len(eligible) > 1 else None
    margin = None
    if runner and rec.leveled_total:
        margin = round((runner.leveled_total - rec.leveled_total) / rec.leveled_total * 100, 2)

    conf = rec.confidence
    if margin is not None and margin < 1:
        conf *= 0.8
        reasons.append(f"Leveled totals of the top two eligible bids are within {margin:.2f}%")
    elif margin is not None and margin < 3:
        conf *= 0.9
        reasons.append(f"Leveled totals of the top two eligible bids are within {margin:.2f}%")
    majors = [f for f in rec.findings if f.severity == "major"]
    if majors:
        conf *= 0.85
        reasons.append(f"Recommended bid has {len(majors)} major issue(s) to resolve before award")
    if not rec.leveled_total_complete:
        conf *= 0.75
        reasons.append("Recommended bid has scope gaps that could not be priced")
    if not rec.base_bid_verified:
        reasons.append("Recommended bid's base price could not be verified in its document")
    skipped = [b for b in ranked if b not in eligible and b.leveled_total is not None and b.leveled_total < rec.leveled_total]
    if skipped:
        reasons.append("Lower-priced bid(s) passed over because of critical issues: " + ", ".join(b.vendor for b in skipped))
    conf = round(max(0.0, min(1.0, conf)), 2)
    if conf < 0.8:
        reasons.append(f"Confidence {conf:.2f} is below the 0.80 auto-approve threshold")
    return Recommendation(
        recommended_bid_id=rec.bid_id,
        recommended_vendor=rec.vendor,
        runner_up_bid_id=runner.bid_id if runner else None,
        margin_to_runner_up_pct=margin,
        confidence=conf,
        human_review=HumanReview(required=bool(reasons), reasons=reasons),
    )


async def _narrate(rec: Recommendation, bids: list[LeveledBid], scope: list[ScopeItem], currency: str, llm: Gemini, tracker: Tracker) -> None:
    facts = {
        "currency": currency,
        "recommended_bid_id": rec.recommended_bid_id,
        "recommended_vendor": rec.recommended_vendor,
        "runner_up_bid_id": rec.runner_up_bid_id,
        "margin_to_runner_up_pct": rec.margin_to_runner_up_pct,
        "human_review_reasons": rec.human_review.reasons,
        "bids": [
            {
                "bid_id": b.bid_id, "vendor": b.vendor, "rank_by_leveled_total": b.rank,
                "base_bid": b.base_bid, "leveled_total": b.leveled_total, "leveled_total_complete": b.leveled_total_complete,
                "lead_time_weeks": [b.lead_time_weeks_min, b.lead_time_weeks_max],
                "adjustments": [{"scope_id": a.scope_id, "kind": a.kind, "amount": a.amount, "basis": a.basis} for a in b.adjustments],
                "findings": [{"severity": f.severity, "title": f.title, "detail": f.detail} for f in b.findings if f.severity != "info"],
            }
            for b in bids
        ],
        "scope": [{"scope_id": s.scope_id, "description": s.description} for s in scope],
    }
    allowed: list[float] = []
    for b in bids:
        for v in (b.base_bid, b.leveled_total, b.line_items_sum, b.lead_time_weeks_min, b.lead_time_weeks_max):
            if v is not None:
                allowed.append(v)
        allowed += [a.amount for a in b.adjustments if a.amount is not None]
        allowed += [ln.amount for ln in b.line_items if ln.amount is not None]
    totals = [b.leveled_total for b in bids if b.leveled_total is not None] + [b.base_bid for b in bids if b.base_bid is not None]
    allowed += [abs(x - y) for x in totals for y in totals]
    if rec.margin_to_runner_up_pct is not None:
        allowed.append(rec.margin_to_runner_up_pct)
    facts_text = json.dumps(facts, indent=1, default=str)
    from ..verify import numbers_in
    allowed += numbers_in(facts_text)

    try:
        out = await llm.structured(tracker, purpose="Write recommendation", system=SYSTEM_WRITER,
                                   prompt=NARRATIVE_PROMPT.format(facts=facts_text), schema=XNarrative, temperature=0.2)
    except Exception as e:  # the report is still useful without the narrative
        tracker.log(f"Narrative failed ({e}); using the computed summary only")
        rec.rationale = [f"Lowest leveled total among bids without critical issues: {rec.recommended_vendor}."] if rec.recommended_vendor else []
        return

    def clean(lines: list[str]) -> list[str]:
        kept = []
        for s in lines:
            s = _tidy_sentence(s)
            if not s:
                continue
            bad = unsupported_numbers(s, allowed)
            if bad:
                tracker.log(f"Dropped a narrative line with unsupported number(s) {bad}: {s[:200]}")
                continue
            kept.append(s)
        return kept

    rec.rationale = clean(out.rationale)
    rec.conditions_before_award = clean(out.conditions_before_award)
    by_id = {b.bid_id: b for b in bids}
    for c in out.clarifications:
        if c.bid_id in by_id:
            by_id[c.bid_id].clarification_questions = clean(c.questions)

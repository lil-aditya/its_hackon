"""Spec and submittal compliance specialist.

Checks a supplier's product data against a specification section, requirement by requirement:
complies, deviates, missing or needs review, citing both documents for every line. Numeric
requirements (ratings, dimensions, warranty periods) are decided by code with unit conversion,
not by the model. Returns a standard submittal review action and draft reviewer comments.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from ..documents import Document, load_documents
from ..llm import GROUNDING_RULES, Gemini, Tracker
from ..schemas import ComplianceReport, ComplianceStatus, HumanReview, RequirementResult
from ..units import compare, parse_quantity
from .common import Ev, ocr_scanned_pages, to_citation

SPECIALIST = "spec_compliance"


class XReq(BaseModel):
    req_id: str = Field(description="R-001, R-002 ... in document order")
    spec_ref: str = Field(description="Article/paragraph reference as written, e.g. '2.1.C'")
    parameter: str = Field(description="Short name, e.g. 'Short-circuit rating'")
    requirement: str = Field(description="The requirement in the spec's words")
    comparator: Literal["min", "max", "equal", "range", "one_of", "presence", "text"] = Field(
        description="min = 'not less than', max = 'not more than / maximum', equal = exact value, presence = feature must be provided, text = qualitative"
    )
    value: str | None = Field(description="Required value with unit, e.g. '100 kA', or null")
    value_max: str | None = Field(description="Upper bound for ranges, else null")
    mandatory: bool = Field(description="false only for optional / preferred / 'where indicated' items")
    checkable_from_product_data: bool = Field(description="false for installation, field testing or site execution requirements")
    evidence: Ev


class XReqList(BaseModel):
    section_number: str | None
    section_title: str | None
    requirements: list[XReq]


class XCheck(BaseModel):
    req_id: str
    status: Literal["complies", "deviates", "missing", "needs_review", "not_applicable"]
    submitted_value: str | None = Field(description="What the submittal states for this requirement, with unit, or null")
    explanation: str = Field(description="One sentence, citing what the submittal says")
    confidence: float
    evidence: list[Ev] = Field(description="Quotes from the SUBMITTAL documents that support the status")


class XProduct(BaseModel):
    manufacturer: str | None
    product: str | None
    evidence: Ev | None


class XCheckList(BaseModel):
    product: XProduct
    checks: list[XCheck]


SYSTEM = (
    "You are a senior electrical engineer reviewing construction submittals against the project specification. "
    "You are exact and conservative: anything the submittal does not clearly show is 'missing', not assumed.\n" + GROUNDING_RULES
)

REQ_PROMPT = """Extract every requirement in this specification section that a product-data submittal review can check:
ratings, construction, components, features, performance, listings/standards compliance, quality certifications, warranty.
Split compound sentences into one requirement per checkable value. Include Part 3 items but mark them
checkable_from_product_data=false when they concern installation or site work.

{doc}
"""

CHECK_PROMPT = """Specification requirements to check:
{reqs}

Submittal documents:
{docs}

For EVERY requirement, decide:
- complies: the submittal clearly states something that meets it.
- deviates: the submittal states something different or weaker (quote it).
- missing: the submittal does not address it, or only offers it as an option not included.
- needs_review: the submittal addresses it but it is ambiguous (e.g. an older code edition, an equivalent claim, unclear units).
- not_applicable: the requirement cannot be checked from product data (installation, field testing).
Give submitted_value exactly as the submittal states it, with units. Evidence must quote the submittal, not the spec.
Also identify the manufacturer and product as the submittal names them.
"""


async def check_submittal(
    spec_file,
    submittal_files: list,
    package: str | None = None,
    llm: Gemini | None = None,
    tracker: Tracker | None = None,
) -> ComplianceReport:
    llm = llm or Gemini()
    tracker = tracker or Tracker(SPECIALIST)
    docs = load_documents([spec_file] + list(submittal_files))
    spec, subs = docs[0], docs[1:]
    tracker.log(f"Loaded spec {spec.file} and {len(subs)} submittal document(s)")
    await ocr_scanned_pages(docs, llm, tracker)

    xreqs = await llm.structured(tracker, purpose="Extract spec requirements", system=SYSTEM,
                                 prompt=REQ_PROMPT.format(doc=spec.to_prompt()), schema=XReqList)
    reqs = _dedupe_reqs(xreqs.requirements)
    tracker.log(f"{len(reqs)} requirement(s) in {xreqs.section_number or spec.file}")

    req_lines = "\n".join(
        f"- {r.req_id} ({r.spec_ref}) {r.parameter}: {r.requirement}"
        + (f" [required: {r.comparator} {r.value}{' to ' + r.value_max if r.value_max else ''}]" if r.value else "")
        for r in reqs
    )
    xcheck = await llm.structured(tracker, purpose="Check submittal against spec", system=SYSTEM,
                                  prompt=CHECK_PROMPT.format(reqs=req_lines, docs="\n\n".join(d.to_prompt() for d in subs)),
                                  schema=XCheckList)
    checks = {c.req_id: c for c in xcheck.checks}

    results: list[RequirementResult] = []
    overrides = 0
    for r in reqs:
        spec_cit = to_citation(spec, r.evidence)
        c = checks.get(r.req_id)
        if c is None:
            results.append(RequirementResult(
                req_id=r.req_id, spec_ref=r.spec_ref, parameter=r.parameter, requirement=r.requirement, required_value=r.value,
                mandatory=r.mandatory, status=ComplianceStatus.needs_review, method="not_found",
                explanation="The model did not assess this requirement; check it by hand.", confidence=0.2, spec_citation=spec_cit))
            continue
        sub_cits = [cit for cit in (_cite_any(subs, e) for e in c.evidence) if cit is not None]
        status = ComplianceStatus(c.status)
        if not r.checkable_from_product_data and status in (ComplianceStatus.missing, ComplianceStatus.needs_review):
            status = ComplianceStatus.not_applicable
        method = "model_judgment"
        conf = max(0.0, min(1.0, c.confidence))
        explanation = c.explanation

        # Deterministic numeric check overrides the model where both sides parse to comparable quantities.
        if r.comparator in ("min", "max", "equal", "range") and r.value and c.submitted_value:
            req_q, sub_q = parse_quantity(r.value), parse_quantity(c.submitted_value)
            req_max = parse_quantity(r.value_max) if r.value_max else None
            if req_q and sub_q:
                ok = compare(req_q, sub_q, r.comparator, req_max)
                if ok is not None and any(cit.verified for cit in sub_cits):
                    new = ComplianceStatus.complies if ok else ComplianceStatus.deviates
                    method = "numeric_check"
                    if new != status:
                        overrides += 1
                        explanation = (f"Numeric check: required {r.comparator} {r.value}"
                                       f"{' to ' + r.value_max if r.value_max else ''}, submitted {c.submitted_value}. "
                                       f"(Model had said '{status.value}'.)")
                    status = new
                    conf = max(conf, 0.95)

        if status in (ComplianceStatus.complies, ComplianceStatus.deviates) and not any(cit.verified for cit in sub_cits):
            # can't show where the submittal says it: don't claim it
            explanation += " (No verifiable quote in the submittal: needs review.)"
            status = ComplianceStatus.needs_review
            conf = min(conf, 0.4)
        results.append(RequirementResult(
            req_id=r.req_id, spec_ref=r.spec_ref, parameter=r.parameter, requirement=r.requirement, required_value=r.value,
            mandatory=r.mandatory, status=status, submitted_value=c.submitted_value, method=method, explanation=explanation,
            confidence=round(conf, 2), spec_citation=spec_cit, submittal_citations=sub_cits))
    if overrides:
        tracker.log(f"Numeric checks overrode the model on {overrides} requirement(s)")

    counts = {s.value: sum(1 for x in results if x.status == s) for s in ComplianceStatus}
    action, reasons = _review_action(results)
    product_cit = _cite_any(subs, xcheck.product.evidence) if xcheck.product.evidence else None
    checked = [x for x in results if x.status != ComplianceStatus.not_applicable]
    conf = round(sum(x.confidence for x in checked) / len(checked), 2) if checked else 0.0
    if conf < 0.8:
        reasons.append(f"Average confidence {conf:.2f} is below 0.80")
    unverified_spec = sum(1 for x in results if x.spec_citation and not x.spec_citation.verified)
    if unverified_spec:
        reasons.append(f"{unverified_spec} requirement(s) could not be traced to the spec text")
    tracker.log(f"Review action: {action} ({counts})")

    return ComplianceReport(
        package=package or (xreqs.section_title or "Submittal review"),
        spec_section=" ".join(x for x in [xreqs.section_number, xreqs.section_title] if x) or spec.file,
        product=xcheck.product.product or subs[0].file,
        manufacturer=xcheck.product.manufacturer,
        product_citation=product_cit,
        counts=counts,
        review_action=action,
        results=results,
        reviewer_comments=_comments(results),
        confidence=conf,
        human_review=HumanReview(required=bool(reasons), reasons=reasons),
        run=tracker.run_info([d.info() for d in docs]),
    )


def _cite_any(docs: list[Document], ev: Ev | None):
    """Cite against whichever submittal document actually contains the quote."""
    if ev is None:
        return None
    best = None
    for d in docs:
        c = to_citation(d, ev)
        if c and c.verified:
            return c
        if c and (best is None or c.match_score > best.match_score):
            best = c
    return best


def _dedupe_reqs(reqs: list[XReq]) -> list[XReq]:
    seen, out = set(), []
    for i, r in enumerate(reqs, start=1):
        key = (r.spec_ref.strip().lower(), r.parameter.strip().lower(), (r.value or "").lower())
        if key in seen:
            continue
        seen.add(key)
        if not r.req_id.strip():
            r.req_id = f"R-{i:03d}"
        out.append(r)
    ids = [r.req_id for r in out]
    if len(set(ids)) != len(ids):
        for i, r in enumerate(out, start=1):
            r.req_id = f"R-{i:03d}"
    return out


def _review_action(results: list[RequirementResult]) -> tuple[str, list[str]]:
    reasons: list[str] = []
    bad = [r for r in results if r.mandatory and r.status in (ComplianceStatus.deviates, ComplianceStatus.missing)]
    review = [r for r in results if r.status == ComplianceStatus.needs_review]
    if review:
        reasons.append(f"{len(review)} requirement(s) need an engineer's judgment: " + ", ".join(r.spec_ref for r in review))
    if len(bad) > 2:
        return "revise_and_resubmit", reasons
    if bad:
        return "make_corrections_noted", reasons
    if review:
        return "make_corrections_noted", reasons
    return "no_exceptions_taken", reasons


def _comments(results: list[RequirementResult]) -> list[str]:
    out = []
    for r in results:
        if r.status not in (ComplianceStatus.deviates, ComplianceStatus.missing, ComplianceStatus.needs_review):
            continue
        where = ""
        if r.submittal_citations:
            c = r.submittal_citations[0]
            where = f" ({c.file} {c.locator})"
        req = f"requires {r.required_value}" if r.required_value else f"requires: {r.requirement}"
        if r.status == ComplianceStatus.deviates:
            out.append(f"{r.spec_ref} {r.parameter}: spec {req}; submittal shows {r.submitted_value}{where}. Revise to comply or submit a substitution request with justification.")
        elif r.status == ComplianceStatus.missing:
            out.append(f"{r.spec_ref} {r.parameter}: spec {req}; not shown in the submittal. Provide data demonstrating compliance.")
        else:
            out.append(f"{r.spec_ref} {r.parameter}: spec {req}; submittal states {r.submitted_value or 'unclear information'}{where}. Engineer to confirm acceptability.")
    return out

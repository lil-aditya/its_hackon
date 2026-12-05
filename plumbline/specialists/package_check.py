"""Package check: read the three specialists' reports together and find what none of them sees alone.

  bids (what was priced)  x  submittal (what will be supplied)  x  delivery (when it arrives)

* A bid line counted as "included" whose product data deviates from the spec is a hidden gap: the
  leveled price assumed a compliant item.
* A bid line left "included with conditions" whose product data confirms the problem turns an open
  question into a known deviation.
* A submittal that must be revised and resubmitted spends schedule float on the PO that carries it.

Linking is deterministic and explainable: a spec requirement is tied to a bid scope line only when they
share at least two specific technical terms (package-wide words such as "switchgear" don't count), and
the shared terms are reported. Every finding cites both documents. No model calls.
"""

from __future__ import annotations

import re
from collections import Counter

from rapidfuzz import fuzz

from ..schemas import (
    AlternativeOption,
    BidLevelingReport,
    Citation,
    ComplianceReport,
    CoverageStatus,
    CrossFinding,
    DeliveryRiskItem,
    DeliveryRiskReport,
    HumanReview,
    PackageCheckReport,
    RequirementResult,
    ScopeItem,
    StageSummary,
)
from .award_stress import poss, stress_test
from .common import fmt_money

_STOP = set("""
a an the and or of to in on at by for with from per as is are be shall must will each all any other than into
not no only up its it this that these those which whichever first occurs include includes included including
provide provided providing required requirement requirements rated rating type types item items unit units
equipment section part general product products data submittal submitted value values minimum maximum min max
ieee ansi nema nfpa iec astm ul nec ibc csa listed labeled per
""".split())

_DONE = {"complies", "not_applicable"}
_ACTION_LABEL = {
    "no_exceptions_taken": "No exceptions taken", "make_corrections_noted": "Make corrections noted",
    "revise_and_resubmit": "Revise and resubmit", "rejected": "Rejected",
}
_STATUS_WORD = {"deviates": "deviates", "missing": "is missing it", "needs_review": "needs review"}


def _n(n: int, word: str, plural: str | None = None) -> str:
    return f"{n} {word if n == 1 else (plural or word + 's')}"


def _tokens(text: str) -> set[str]:
    out: set[str] = set()
    for w in re.findall(r"\d+\.\d+|[a-z][a-z0-9]*|\d{2,}", (text or "").lower()):
        if w in _STOP or (len(w) < 3 and not w[0].isdigit()):
            continue
        if len(w) > 4 and w.endswith("s") and not w.endswith(("ss", "us", "is")):
            w = w[:-1]
        out.add(w)
    return out


def _req_text(r: RequirementResult) -> str:
    return f"{r.parameter} {r.requirement} {r.required_value or ''}"


def _same_vendor(a: str | None, b: str | None) -> bool:
    if not a or not b:
        return False
    strip = lambda s: re.sub(r"\b(inc|llc|ltd|co|corp|company|pvt|private|limited|the|fictional)\b\.?", "", s.lower())
    return fuzz.token_set_ratio(strip(a), strip(b)) >= 85


class _Linker:
    """Ties spec requirements to bid scope lines by shared specific terms."""

    def __init__(self, scope: list[ScopeItem], package: str):
        self.scope = scope
        self.toks = {s.scope_id: _tokens(s.description) for s in scope}
        df = Counter(t for ts in self.toks.values() for t in ts)
        generic = {t for t, n in df.items() if n > max(2, len(scope) // 4)} | _tokens(package)
        self.toks = {k: v - generic for k, v in self.toks.items()}

    def link(self, r: RequirementResult) -> tuple[ScopeItem | None, list[str]]:
        rt = _tokens(_req_text(r))
        best, shared = None, set()
        for s in self.scope:
            common = rt & self.toks[s.scope_id]
            if len(common) > len(shared):
                best, shared = s, common
        if len(shared) < 2:
            return None, []
        return best, sorted(shared)


def _first(cits: list[Citation] | None) -> list[Citation]:
    return [c for c in (cits or [])[:1] if c]


def _delivery_item(rep: DeliveryRiskReport | None, vendor: str | None, package_terms: set[str]) -> DeliveryRiskItem | None:
    if rep is None or not vendor:
        return None
    cands = [i for i in rep.items if _same_vendor(i.vendor, vendor)]
    cands.sort(key=lambda i: len(_tokens(i.description) & package_terms), reverse=True)
    return cands[0] if cands else None


def check_package(
    bids: BidLevelingReport,
    submittals: list[ComplianceReport] | None = None,
    delivery: DeliveryRiskReport | None = None,
) -> PackageCheckReport:
    cur = bids.currency
    submittals = submittals or []
    rec_bid = next((b for b in bids.bids if b.bid_id == bids.recommendation.recommended_bid_id), None)
    vendor = rec_bid.vendor if rec_bid else None
    st = bids.stress_test or stress_test(bids)
    findings: list[CrossFinding] = []
    stages: list[StageSummary] = []
    reasons: list[str] = []

    # ---- stage 1: award
    if rec_bid:
        robust = st.holds_across_gap_prices
        stages.append(StageSummary(
            stage="award", status="good" if robust and not bids.recommendation.human_review.required else "warn",
            headline=f"{vendor} at {fmt_money(rec_bid.leveled_total, cur)} leveled",
            detail=(f"{bids.recommendation.margin_to_runner_up_pct:g}% below the next eligible bid. " if bids.recommendation.margin_to_runner_up_pct is not None else "")
                   + st.verdict,
            citations=_first([rec_bid.base_bid_citation] if rec_bid.base_bid_citation else [])))
    else:
        stages.append(StageSummary(stage="award", status="crit", headline="No eligible bid",
                                   detail="Every bid has a critical issue or no verifiable price."))
        reasons.append("No eligible bid to award")

    # ---- stage 2: the recommended vendor's submittal vs its own bid
    sub = next((s for s in submittals if _same_vendor(s.manufacturer, vendor)), None)
    consistent = 0
    if sub is None:
        stages.append(StageSummary(stage="submittal", status="neutral", headline="No product data from the recommended vendor",
                                   detail="Ask for product data before award to check it against the spec."
                                          if submittals else "No submittal was provided."))
    else:
        linker = _Linker(bids.scope, bids.package)
        cov = {c.scope_id: c for c in rec_bid.coverage} if rec_bid else {}
        unlinked: list[RequirementResult] = []
        for r in sub.results:
            s, shared = linker.link(r)
            cv = cov.get(s.scope_id) if s else None
            if r.status.value in _DONE:
                if cv and cv.status == CoverageStatus.included:
                    consistent += 1
                continue
            if cv is None:
                if r.mandatory and r.status.value in ("deviates", "missing"):
                    unlinked.append(r)
                continue
            cits = _first(cv.citations) + _first([r.spec_citation] if r.spec_citation else []) + _first(r.submittal_citations)
            got = r.submitted_value or "nothing stated"
            need = r.required_value or r.requirement
            word = _STATUS_WORD.get(r.status.value, r.status.value)
            # a bid condition only "covers" this requirement if the condition talks about the same thing
            about_this = len(_tokens(cv.note) & _tokens(_req_text(r))) >= 2
            if cv.status == CoverageStatus.included_with_conditions and not about_this:
                findings.append(CrossFinding(
                    severity="major" if r.status.value != "needs_review" else "minor", kind="hidden_gap",
                    title=f"{s.scope_id} has a deviation the bid didn't mention",
                    detail=(f"The bid's only condition on {s.scope_id} was: {cv.note.rstrip('.')}. The product data also shows "
                            f"{got} where spec {r.spec_ref} requires {need}. The leveled price assumed a compliant item: "
                            f"ask {vendor} to supply it at the bid price."),
                    scope_id=s.scope_id, req_ids=[r.req_id], linked_by=shared, citations=cits))
            elif cv.status in (CoverageStatus.included, CoverageStatus.alternate):
                findings.append(CrossFinding(
                    severity="major" if r.status.value != "needs_review" else "minor", kind="hidden_gap",
                    title=f"{s.scope_id} was priced as included, but the product {word}",
                    detail=(f"The bid counts {s.scope_id} ({s.description}) as included, so leveling added nothing for it. "
                            f"The product data shows {got} where spec {r.spec_ref} requires {need}. The leveled price assumed "
                            f"a compliant item: ask {vendor} to supply it at the bid price."),
                    scope_id=s.scope_id, req_ids=[r.req_id], linked_by=shared, citations=cits))
            elif cv.status == CoverageStatus.included_with_conditions:
                findings.append(CrossFinding(
                    severity="major" if r.status.value == "deviates" else "minor", kind="condition_confirmed",
                    title=f"{s.scope_id} bid condition confirmed by the product data",
                    detail=(f"At bid stage this was an open question: {cv.note.rstrip('.')}. The product data settles it: "
                            f"{got}, against {need} in spec {r.spec_ref}. Treat it as a deviation, not a clarification."),
                    scope_id=s.scope_id, req_ids=[r.req_id], linked_by=shared, citations=cits))
        if unlinked:
            names = "; ".join(f"{r.parameter} ({r.spec_ref}: {r.submitted_value or 'not stated'})" for r in unlinked)
            findings.append(CrossFinding(
                severity="major", kind="unflagged_deviation",
                title=f"{_n(len(unlinked), 'spec deviation')} the bid never mentioned",
                detail=(f"The bid offered the equipment per the drawings with no exception for these, so the leveled price "
                        f"assumed they comply: {names}. Fixing them may cost money after award."),
                req_ids=[r.req_id for r in unlinked],
                citations=[c for r in unlinked[:4] for c in _first(r.submittal_citations)]))
        n_bad = sum(sub.counts.get(k, 0) for k in ("deviates", "missing"))
        bad_action = sub.review_action in ("revise_and_resubmit", "rejected")
        stages.append(StageSummary(
            stage="submittal", status="crit" if bad_action else "warn" if sub.review_action == "make_corrections_noted" else "good",
            headline=f"{_ACTION_LABEL[sub.review_action]}: {_n(n_bad, 'deviation')}",
            detail=f"{sub.product} checked against {sub.spec_section}, {len(sub.results)} requirements.",
            citations=_first([sub.product_citation] if sub.product_citation else [])))
        if bad_action:
            reasons.append(f"{poss(vendor)} product data was returned: {_ACTION_LABEL[sub.review_action].lower()}")

    # ---- stage 3: delivery of the same package
    item = _delivery_item(delivery, vendor, _tokens(bids.package) | (_tokens(bids.scope[0].description) if bids.scope else set()))
    if item is None:
        stages.append(StageSummary(stage="delivery", status="neutral", headline="No matching purchase order",
                                   detail="No PO line from the recommended vendor in the delivery report."
                                          if delivery else "No delivery report was provided."))
    else:
        fl = item.float_days
        resub = sub is not None and sub.review_action in ("revise_and_resubmit", "rejected")
        dstatus = {"critical": "crit", "high": "serious", "medium": "warn", "low": "good"}.get(item.risk_level, "neutral")
        stages.append(StageSummary(
            stage="delivery", status="warn" if (resub and dstatus == "good") else dstatus,
            headline=f"{item.po_ref or item.item_id}: {fl} days of float" if fl is not None else f"{item.po_ref or item.item_id}",
            detail=(f"Needed on site {item.required_on_site}, expected {item.expected_delivery_p50} (p50). "
                    + ("Its activity is on the critical path." if item.on_critical_path else "")),
            citations=_first([item.po_citation] if item.po_citation else [])))
        if sub is not None and sub.review_action in ("revise_and_resubmit", "rejected") and fl is not None:
            lead_q = (rec_bid.lead_time_citation.quote if rec_bid and rec_bid.lead_time_citation else "") or ""
            after_approval = bool(re.search(r"approv", lead_q, re.I))
            findings.append(CrossFinding(
                severity="critical" if fl <= 0 else "major" if (item.on_critical_path or fl < 21) else "minor",
                kind="resubmittal_float",
                title=f"The resubmittal has {max(fl, 0)} days before it delays {'the project' if item.on_critical_path else 'this activity'}",
                detail=(f"The product data must be revised and resubmitted. {item.po_ref or item.item_id} ({item.description}) has "
                        f"{fl} days of float before it is needed on site"
                        + (", and the activity that needs it is on the critical path, so any delay beyond that moves completion day for day. " if item.on_critical_path else ". ")
                        + ("The bid's lead time runs from approved drawings, so every day of resubmittal is a day of delivery. " if after_approval
                           else "If the factory will not release production before approval, the resubmittal cycle comes out of this float. ")
                        + f"Set a resubmittal deadline well inside {max(fl, 0)} days."),
                citations=_first([item.po_citation] if item.po_citation else []) + _first([rec_bid.lead_time_citation] if rec_bid and rec_bid.lead_time_citation else [])))
            if item.on_critical_path:
                reasons.append(f"Resubmittal runs against {fl} days of float on a critical-path delivery")

    # ---- alternatives: other bidders whose product data we have
    alts: list[AlternativeOption] = []
    for s in submittals:
        if s is sub:
            continue
        b = next((x for x in bids.bids if _same_vendor(x.vendor, s.manufacturer)), None)
        if b is None:
            continue
        delta = (b.leveled_total - rec_bid.leveled_total) if (rec_bid and b.leveled_total is not None and rec_bid.leveled_total) else None
        n_bad = sum(s.counts.get(k, 0) for k in ("deviates", "missing"))
        eligible = b.leveled_total is not None and not any(f.severity == "critical" for f in b.findings)
        alts.append(AlternativeOption(vendor=b.vendor, leveled_total=b.leveled_total, delta_vs_recommended=delta,
                                      delta_pct=round(delta / rec_bid.leveled_total * 100, 1) if delta is not None else None,
                                      eligible=eligible, review_action=s.review_action, deviations=n_bad))
        if sub is None and rec_bid is not None:
            findings.append(CrossFinding(
                severity="info", kind="alternative",
                title=f"Only {poss(b.vendor)} product data was checked",
                detail=(f"{b.vendor}: {_n(n_bad, 'deviation')} ({_ACTION_LABEL[s.review_action].lower()}). There is no product data "
                        f"from {vendor}, the recommended bidder, so its bid can't be checked against the spec yet. Ask for it before award."),
                citations=_first([s.product_citation] if s.product_citation else [])))
        elif sub is not None and delta is not None and n_bad < sum(sub.counts.get(k, 0) for k in ("deviates", "missing")):
            findings.append(CrossFinding(
                severity="info", kind="alternative",
                title=f"{poss(b.vendor)} product is closer to the spec",
                detail=(f"{b.vendor}: {_n(n_bad, 'deviation')} ({_ACTION_LABEL[s.review_action].lower()}), leveled at "
                        f"{fmt_money(b.leveled_total, cur)}, {fmt_money(abs(delta), cur)} ({abs(delta) / rec_bid.leveled_total * 100:.1f}%) "
                        f"{'more' if delta > 0 else 'less'} than {vendor}. Compare that with what it would cost {vendor} to fix its deviations."
                        + ("" if eligible else " Note: this bid has a critical issue of its own.")),
                citations=_first([s.product_citation] if s.product_citation else []) + _first([b.base_bid_citation] if b.base_bid_citation else [])))

    hidden = [f for f in findings if f.kind in ("hidden_gap", "unflagged_deviation")]
    confirmed = [f for f in findings if f.kind == "condition_confirmed"]
    if hidden:
        n_hidden = sum(max(1, len(f.req_ids)) for f in hidden)
        reasons.append(f"{_n(n_hidden, 'spec deviation')} the bid price didn't account for")
    if confirmed:
        reasons.append(f"{_n(len(confirmed), 'open bid condition')} confirmed as real deviations")
    if st.holds_across_gap_prices is False:
        reasons.append("The award changes under other reasonable gap prices")
    if rec_bid is None or (sub is not None and sub.review_action in ("revise_and_resubmit", "rejected")):
        level, verdict = "hold", (f"Hold the award to {vendor} until its product data complies" if rec_bid else "Nothing to award")
    elif hidden or confirmed or bids.recommendation.human_review.required:
        level, verdict = "conditions", f"Award to {vendor} with conditions"
    else:
        level, verdict = "ready", f"Ready to award to {vendor}"
    order = {"critical": 0, "major": 1, "minor": 2, "info": 3}
    kinds = ["resubmittal_float", "hidden_gap", "unflagged_deviation", "condition_confirmed", "alternative", "consistent"]
    findings.sort(key=lambda f: (order[f.severity], kinds.index(f.kind), f.scope_id or ""))
    return PackageCheckReport(
        package=bids.package, vendor=vendor, currency=cur, verdict=verdict, verdict_level=level,
        stages=stages, findings=findings, alternatives=alts, consistent_links=consistent, stress_test=st,
        human_review=HumanReview(required=bool(reasons), reasons=reasons),
    )

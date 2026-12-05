"""Award stress test: does the recommendation survive the numbers we had to estimate?

Leveling has to guess some numbers. A missing scope item is priced at the median of the other
bids, and an arithmetic mismatch is leveled at the higher figure. This module re-runs the award with
those guesses at their extremes (lowest and highest price any other bidder charged; either reading
of the arithmetic) and reports whether the winner changes. It also prices commercial terms the
leveled total ignores: the break-even cost of money at which an advance deposit erases the lead.

Pure code over the report; no model calls. Ranges are deliberately conservative: the recommended
bid is taken at its worst case and every rival at its best case.
"""

from __future__ import annotations

import re

from ..schemas import (
    AwardStressTest,
    BidLevelingReport,
    BidScenario,
    CoverageStatus,
    LeveledBid,
    ScenarioComponent,
    StressCheck,
)
from .common import fmt_money

def poss(name: str) -> str:
    return name + ("'" if name.endswith("s") else "'s")


_PRICED = (CoverageStatus.included, CoverageStatus.included_with_conditions, CoverageStatus.alternate)


def _advance(b: LeveledBid) -> tuple[float | None, float | None]:
    """Percent paid before delivery, read from a verified quote (never from the model's paraphrase)."""
    from .bid_leveling import _ADVANCE_RE  # local import: bid_leveling imports this module

    quotes = [t.citation for t in b.terms if t.category in ("deposit", "payment", "advance")]
    quotes += [c for f in b.findings if f.category in ("deposit", "payment", "advance") for c in f.citations]
    for c in quotes:
        if not (c and c.verified):
            continue
        m = _ADVANCE_RE.search(c.quote)
        if m:
            pct = float(m.group(1) or m.group(4))
            if pct > 0 and b.base_bid:
                return pct, round(b.base_bid * pct / 100, 2)
    return None, None


def _scenario(b: LeveledBid, priced: dict[str, list[tuple[float, str]]]) -> BidScenario:
    comps: list[ScenarioComponent] = []
    unbounded = False
    for a in b.adjustments:
        if a.amount is None:
            unbounded = True
            continue
        if a.kind == "plug_missing_scope":
            others = [p for p, bid_id in priced.get(a.scope_id or "", []) if bid_id != b.bid_id]
            lo, hi = (min(others), max(others)) if others else (a.amount, a.amount)
            comps.append(ScenarioComponent(label=f"{a.scope_id} gap price", scope_id=a.scope_id, kind=a.kind,
                                           low=lo, mid=a.amount, high=max(hi, a.amount)))
        elif a.kind == "arithmetic_correction":
            # either the stated total governs (0) or the line items do (the correction)
            comps.append(ScenarioComponent(label="Arithmetic: which figure governs", kind=a.kind,
                                           low=min(0.0, a.amount), mid=a.amount, high=max(0.0, a.amount)))
        else:
            comps.append(ScenarioComponent(label=f"{a.scope_id or ''} {a.kind.replace('_', ' ')}".strip(),
                                           scope_id=a.scope_id, kind=a.kind, low=a.amount, mid=a.amount, high=a.amount))
    crit = [f.title for f in b.findings if f.severity == "critical"]
    base = b.base_bid
    pct, amount = _advance(b)
    return BidScenario(
        bid_id=b.bid_id, vendor=b.vendor, base_bid=base,
        eligible=b.leveled_total is not None and not crit,
        low=round(base + sum(c.low for c in comps), 2) if base is not None else None,
        mid=b.leveled_total,
        high=None if (base is None or unbounded) else round(base + sum(c.high for c in comps), 2),
        components=comps, advance_pct=pct, advance_amount=amount,
        advance_weeks=b.lead_time_weeks_max if amount else None,
        critical_issues=crit,
    )


def stress_test(report: BidLevelingReport) -> AwardStressTest:
    cur = report.currency
    priced: dict[str, list[tuple[float, str]]] = {}
    for b in report.bids:
        for cv in b.coverage:
            if cv.price is not None and cv.status in _PRICED:
                priced.setdefault(cv.scope_id, []).append((cv.price, b.bid_id))
    scen = [_scenario(b, priced) for b in report.bids]
    rec_id = report.recommendation.recommended_bid_id
    rec = next((s for s in scen if s.bid_id == rec_id), None)
    if rec is None:
        return AwardStressTest(recommended_bid_id=None, holds_across_gap_prices=None,
                               verdict="No award to test: no bid is eligible.", bids=scen)

    checks: list[StressCheck] = []
    rivals = sorted((s for s in scen if s.eligible and s.bid_id != rec.bid_id and s.low is not None), key=lambda s: s.low)
    holds: bool | None = None

    # 1. gap prices and arithmetic readings, at their extremes
    if rec.high is None:
        checks.append(StressCheck(kind="unpriced_gap", holds=None,
                                  text=f"{rec.vendor} has a scope gap no other bid prices, so its worst case is unknown. "
                                       "An estimator must price it before the award can be stress-tested."))
    elif not rivals:
        holds = True
        checks.append(StressCheck(kind="gap_prices", holds=True, text=f"{rec.vendor} is the only eligible bid."))
    else:
        best_rival = rivals[0]
        cushion = round(best_rival.low - rec.high, 2)
        holds = cushion > 0
        if holds:
            text = (f"{rec.vendor} stays lowest under every gap price and arithmetic reading. Even at its worst case "
                    f"({fmt_money(rec.high, cur)}) it is {fmt_money(cushion, cur)} below {poss(best_rival.vendor)} best case "
                    f"({fmt_money(best_rival.low, cur)}).")
        else:
            swing = sorted((c for s in (rec, best_rival) for c in s.components if c.high != c.low),
                           key=lambda c: c.high - c.low, reverse=True)
            drivers = ", ".join(dict.fromkeys(c.scope_id or "arithmetic" for c in swing[:3])) or "the estimated items"
            text = (f"The award can flip. {poss(best_rival.vendor)} best case ({fmt_money(best_rival.low, cur)}) is below "
                    f"{poss(rec.vendor)} worst case ({fmt_money(rec.high, cur)}). Get firm prices for {drivers} before award.")
        checks.append(StressCheck(kind="gap_prices", holds=holds, text=text, value=cushion))

    # 2. the advance deposit's cost of money, as a break-even rate (the buyer knows their own rate; we don't)
    runner = min((s for s in scen if s.eligible and s.bid_id != rec.bid_id and s.mid is not None),
                 key=lambda s: s.mid, default=None)
    if rec.advance_amount and rec.advance_weeks and runner and rec.mid is not None:
        carry_rec = rec.advance_amount * rec.advance_weeks / 52
        carry_run = (runner.advance_amount or 0) * (runner.advance_weeks or 0) / 52
        gap = runner.mid - rec.mid
        if carry_rec > carry_run and gap > 0:
            rate = gap / (carry_rec - carry_run)
            checks.append(StressCheck(
                kind="deposit_cost", holds=None, value=round(rate * 100, 2),
                text=(f"{rec.vendor} asks for {rec.advance_pct:g}% up front ({fmt_money(rec.advance_amount, cur)}), paid about "
                      f"{rec.advance_weeks:g} weeks before delivery. If your cost of money is above {rate * 100:.1f}% a year, "
                      f"that cost erases its {fmt_money(gap, cur)} lead over {runner.vendor}.")))

    # 3. bids set aside for critical issues: would fixing the issue change anything?
    for s in scen:
        if s.eligible or s.bid_id == rec.bid_id or s.low is None or not s.critical_issues:
            continue
        ref = rec.high if rec.high is not None else rec.mid
        issue = s.critical_issues[0].rstrip(".")
        if not issue[:2].isupper() and not re.match(r"\w+[A-Z]", issue.split(" ")[0]):  # keep acronyms like IEEMA
            issue = issue[:1].lower() + issue[1:]
        if ref is not None and s.low > ref:
            checks.append(StressCheck(
                kind="critical_resolved", holds=True, value=round(s.low - ref, 2),
                text=f"Even if {s.vendor} fixed its critical issue ({issue}), its best case ({fmt_money(s.low, cur)}) "
                     f"is still above {poss(rec.vendor)} worst case."))
        elif ref is not None:
            checks.append(StressCheck(
                kind="critical_resolved", holds=False, value=round(s.low - ref, 2),
                text=(f"If {s.vendor} fixed its critical issue ({issue}), it could be lowest: its best case "
                      f"({fmt_money(s.low, cur)}) is below {poss(rec.vendor)} worst case ({fmt_money(ref, cur)}). "
                      "Worth asking it to remove the issue before award.")))

    if holds is None:
        verdict = "Not testable yet: an unpriced gap leaves the recommended bid without an upper bound."
    elif not holds:
        verdict = "Fragile: the estimated gap prices can change the winner."
    elif any(c.kind == "critical_resolved" and c.holds is False for c in checks):
        verdict = "Holds on price, but a bid set aside for a critical issue could win if the issue is fixed."
    elif any(c.kind == "deposit_cost" for c in checks):
        verdict = "Holds across every gap price. Payment terms, not price, are what could change the decision."
    else:
        verdict = "Robust: the award holds across every gap price and arithmetic reading."
    return AwardStressTest(recommended_bid_id=rec.bid_id, holds_across_gap_prices=holds, verdict=verdict,
                           checks=checks, bids=scen)

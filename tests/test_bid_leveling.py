"""Bid-leveling math on the Project Alpha sample, with the model replaced by fixed answers.

Checks the deterministic part: quote/number verification, arithmetic check, gap pricing from the
other bids, lead time vs required on-site date, validity, ranking and the award decision.
"""

import asyncio
from pathlib import Path

from plumbline.specialists import bid_leveling as bl
from plumbline.specialists.common import Ev

D = Path(__file__).resolve().parent.parent / "samples" / "project_alpha" / "switchgear_bids"
BIDS = ["Bid_A_Northgate_Electrical_Supply.pdf", "Bid_B_Ridgeline_Switchgear.pdf", "Bid_C_Castellan_Power_Products.pdf",
        "Bid_D_Brightwater_Electric_BidForm.xlsx", "Bid_E_Summit_Ridge_Power.docx"]


def line(desc, amount, loc, quote):
    return bl.XLine(description=desc, quantity=None, unit=None, unit_price=None, amount=amount,
                    included_no_charge=amount is None, evidence=Ev(loc=loc, quote=quote))


def cov(sid, status, price=None, loc="p1", quote=""):
    return bl.XCoverage(scope_id=sid, status=status, price=price, reasoning="test", confidence=0.9,
                        evidence=[Ev(loc=loc, quote=quote)] if quote else [])


def term(cat, number, unit, loc, quote):
    return bl.XTerm(category=cat, text=quote, number=number, unit=unit, evidence=Ev(loc=loc, quote=quote))


SCOPE = bl.XScope(
    package="26 23 00 Low-Voltage Switchgear", currency="USD", required_on_site="2027-10-04", anticipated_award="2027-01-11",
    drawing_review_weeks=2,
    items=[bl.XScopeItem(scope_id=f"S-{i:02d}", description=d, category=c, quantity=None, evidence=Ev(loc="p1", quote=q))
           for i, (d, c, q) in enumerate([
               ("Switchgear lineups", "equipment", "SWGR-2B per E-601 to E-604"),
               ("Draw-out breakers", "equipment", "Draw-out low-voltage power circuit breakers"),
               ("Metering, Modbus TCP", "equipment", "Revenue-grade power metering at mains"),
               ("SPD", "equipment", "Surge protective devices (SPD) on each main bus"),
               ("Witnessed FAT", "testing", "Witnessed factory acceptance test"),
               ("Freight DDP", "logistics", "Freight, delivered DDP jobsite"),
               ("Start-up and NETA testing", "service", "Factory-authorized field start-up and testing to NETA ATS"),
               ("Arc flash study", "study", "Short-circuit, protective device coordination and arc flash study"),
               ("Submittals and O&M", "documentation", "Submittals, record drawings and O&M manuals"),
               ("Spare parts", "spares", "Spare parts: one spare breaker of each frame size"),
               ("Training 8 h", "training", "On-site owner training, 8 hours, recorded"),
               ("Warranty 24/30", "warranty", "Warranty: 24 months from energization or 30 months from shipment"),
           ], start=1)],
    commercial_requirements=[bl.XRequirement(category="validity", text="firm for 90 days", number=90, unit="days",
                                             evidence=Ev(loc="p1", quote="Prices shall remain firm for 90 days from the bid due date."))],
)

EXTRACT = {
    "Bid_A": bl.XBid(vendor_name="Northgate Electrical Supply", proposal_ref="NES-Q-88412", bid_date="2026-11-28", currency="USD",
                     base_bid_total=4862500, base_bid_evidence=Ev(loc="p1", quote="TOTAL BASE BID | $4,862,500.00"),
                     line_items=[line("SWGR x4", 4512000, "p1", "n/a")][:0] + [
                         line("SWGR-1A", 1128000, "p1", "SWGR-1A 480Y/277 V 4000 A 100 kA lineup"),
                         line("SWGR-1B", 1128000, "p1", "SWGR-1B (as item 1) | $1,128,000.00"),
                         line("SWGR-2A", 1128000, "p1", "SWGR-2A (as item 1) | $1,128,000.00"),
                         line("SWGR-2B", 1128000, "p1", "SWGR-2B (as item 1) | $1,128,000.00"),
                         line("FAT", 14500, "p1", "Witnessed factory acceptance test, 2 days | $14,500.00"),
                         line("Freight", 62000, "p1", "Freight DDP jobsite Manassas VA incl. unloading supervision | $62,000.00"),
                         line("Start-up", 96000, "p1", "Field start-up and NETA ATS testing | $96,000.00"),
                         line("Spares", 71000, "p1", "Spare parts per RFQ S-10 | $71,000.00"),
                         line("Training", 8500, "p1", "Owner training, 8 hours, recorded | $8,500.00"),
                         line("PM", 98500, "p1", "Project management and documentation | $98,500.00"),
                     ],
                     alternates=[line("Arc flash study", 18500, "p1", "ADD $18,500.00")],
                     lead_time_weeks_min=32, lead_time_weeks_max=34, lead_time_basis="ARO", drawings_submitted_weeks_after_order=None,
                     lead_time_evidence=Ev(loc="p1", quote="Lead time: 32-34 weeks ARO."),
                     terms=[term("validity", 90, "days", "p1", "Pricing firm for 90 days from 2026-11-30.")], exclusions=[], qualifications=[]),
    "Bid_B": bl.XBid(vendor_name="Ridgeline Switchgear Co.", proposal_ref=None, bid_date=None, currency="USD",
                     base_bid_total=4615000, base_bid_evidence=Ev(loc="p1", quote="Total | $4,615,000"),
                     line_items=[line("Lineups", 4436000, "p1", "metering, SPD | $4,436,000"),
                                 line("Study", 21000, "p1", "arc flash study with labels | $21,000"),
                                 line("Training", 9000, "p1", "Owner training, 8 hours | $9,000"),
                                 line("PM", 149000, "p1", "Project management | $149,000"),
                                 line("Total", 4615000, "p1", "Total | $4,615,000")],
                     alternates=[], lead_time_weeks_min=36, lead_time_weeks_max=40, lead_time_basis="ARO", drawings_submitted_weeks_after_order=None,
                     lead_time_evidence=Ev(loc="p1", quote="Shipment 36-40 weeks ARO."),
                     terms=[term("validity", 30, "days", "p2", "This proposal is valid for 30 days from the date above.")], exclusions=[], qualifications=[]),
    "Bid_C": bl.XBid(vendor_name="Castellan Power Products", proposal_ref=None, bid_date=None, currency="USD",
                     base_bid_total=4780000, base_bid_evidence=Ev(loc="p1", quote="our lump-sum price of $4,780,000.00"),
                     line_items=[line("1A/1B", 2208000, "p1", "two at $1,104,000.00 each, $2,208,000.00"),
                                 line("2A/2B", 2208000, "p1", "lineups SWGR-2A and SWGR-2B, two at $1,104,000.00 each, $2,208,000.00"),
                                 line("FAT", 12000, "p1", "witnessed factory acceptance test, $12,000.00"),
                                 line("Freight", 58000, "p1", "freight delivered DDP jobsite, $58,000.00"),
                                 line("Start-up", 88000, "p1", "field start-up and NETA ATS testing, $88,000.00"),
                                 line("Spares", 64000, "p1", "spare parts per S-10, $64,000.00"),
                                 line("Training", 6000, "p1", "owner training, $6,000.00"),
                                 line("PM", 168000, "p1", "project management and documentation, $168,000.00")],
                     alternates=[], lead_time_weeks_min=30, lead_time_weeks_max=32, lead_time_basis="after_approved_drawings",
                     drawings_submitted_weeks_after_order=4, lead_time_evidence=Ev(loc="p1", quote="Our lead time is 30-32 weeks after approved drawings."),
                     terms=[term("validity", 60, "days", "p1", "This proposal remains valid for 60 days.")], exclusions=[], qualifications=[]),
    "Bid_D": bl.XBid(vendor_name="Brightwater Electric Supply", proposal_ref=None, bid_date=None, currency="USD",
                     base_bid_total=4935000, base_bid_evidence=Ev(loc="Bid Form!R16", quote="TOTAL BASE BID | Extended Price: 4935000"),
                     line_items=[], alternates=[], lead_time_weeks_min=44, lead_time_weeks_max=48, lead_time_basis="ARO",
                     drawings_submitted_weeks_after_order=None, lead_time_evidence=Ev(loc="Terms!R2", quote="Lead time | Value: 44-48 weeks ARO"),
                     terms=[term("validity", 90, "days", "Terms!R3", "Bid validity | Value: 90 days")], exclusions=[], qualifications=[]),
    "Bid_E": bl.XBid(vendor_name="Summit Ridge Power", proposal_ref=None, bid_date=None, currency="USD",
                     base_bid_total=4698000, base_bid_evidence=Ev(loc="table1R9", quote="Total base bid | 4,698,000"),
                     line_items=[], alternates=[], lead_time_weeks_min=34, lead_time_weeks_max=34, lead_time_basis="ARO",
                     drawings_submitted_weeks_after_order=None, lead_time_evidence=Ev(loc="para7", quote="Lead time: 34 weeks ARO, firm."),
                     terms=[term("validity", 90, "days", "para10", "Prices are firm for 90 days.")], exclusions=[], qualifications=[]),
}

COVERAGE = {
    "Bid_A": [cov("S-05", "included", 14500, "p1", "Witnessed factory acceptance test, 2 days | $14,500.00"),
              cov("S-06", "included", 62000, "p1", "unloading supervision | $62,000.00"),
              cov("S-07", "included", 96000, "p1", "Field start-up and NETA ATS testing | $96,000.00"),
              cov("S-08", "alternate", 18500, "p1", "ADD $18,500.00"),
              cov("S-10", "included", 71000, "p1", "Spare parts per RFQ S-10 | $71,000.00"),
              cov("S-11", "included", 8500, "p1", "Owner training, 8 hours, recorded | $8,500.00")],
    "Bid_B": [cov("S-05", "excluded", None, "p1", "customer-witnessed testing is not included in this proposal"),
              cov("S-06", "excluded", None, "p2", "Freight is not included."),
              cov("S-07", "excluded", None, "p1", "are not included in the price above"),
              cov("S-08", "included", 21000, "p1", "arc flash study with labels | $21,000"),
              cov("S-10", "not_addressed"),
              cov("S-11", "included", 9000, "p1", "Owner training, 8 hours | $9,000")],
    "Bid_C": [cov("S-05", "included", 12000, "p1", "witnessed factory acceptance test, $12,000.00"),
              cov("S-06", "included", 58000, "p1", "freight delivered DDP jobsite, $58,000.00"),
              cov("S-07", "included", 88000, "p1", "field start-up and NETA ATS testing, $88,000.00"),
              cov("S-08", "excluded", None, "p1", "arc flash study is by others"),
              cov("S-10", "included", 64000, "p1", "spare parts per S-10, $64,000.00"),
              cov("S-11", "included_with_conditions", 6000, "p1", "owner training, $6,000.00")],
    "Bid_D": [cov("S-05", "included", 16000, "Bid Form!R9", "Witnessed factory acceptance test | Qty: 1 | Unit: lot | Unit Price: 16000"),
              cov("S-06", "included", 66500, "Bid Form!R10", "Freight DDP jobsite incl. unloading supervision | Qty: 1 | Unit: lot | Unit Price: 66500"),
              cov("S-07", "included", 104000, "Bid Form!R11", "Field start-up and NETA ATS testing | Qty: 1 | Unit: lot | Unit Price: 104000"),
              cov("S-08", "included", 19500, "Bid Form!R12", "Short-circuit, coordination and arc flash study | Qty: 1 | Unit: lot | Unit Price: 19500"),
              cov("S-10", "included", 78000, "Bid Form!R13", "Spare parts per S-10 | Qty: 1 | Unit: lot | Unit Price: 78000"),
              cov("S-11", "included", 10000, "Bid Form!R14", "Owner training (8 hours) | Qty: 1 | Unit: lot | Unit Price: 10000")],
    "Bid_E": [cov("S-03", "included_with_conditions", None, "para5", "Power meters communicate via Modbus RTU (RS-485)."),
              cov("S-05", "included", None, "table1R3", "Included at no charge"),
              cov("S-06", "included", 60000, "table1R4", "Freight DDP jobsite Manassas VA | 60,000"),
              cov("S-07", "included", 92000, "table1R5", "Field start-up and NETA ATS testing | 92,000"),
              cov("S-08", "included", 17000, "table1R6", "arc flash study with labels | 17,000"),
              cov("S-10", "excluded", None, "para6", "Spare parts are not included in this quotation."),
              cov("S-11", "included", 7500, "table1R7", "Owner training, 8 hours, recorded | 7,500")],
}

RISKS = {
    "Bid_B": [bl.XRisk(category="escalation", severity="critical", title="Uncapped metals escalation", detail="Price can rise at release.",
                       evidence=Ev(loc="p2", quote="There is no cap on this adjustment."), confidence=0.95)],
    "Bid_E": [bl.XRisk(category="warranty", severity="major", title="Warranty 12 months", detail="Short of 24/30 months.",
                       evidence=Ev(loc="para9", quote="5. Warranty: 12 months from shipment."), confidence=0.9),
              bl.XRisk(category="deposit", severity="major", title="25% deposit", detail="RFQ allows no deposits.",
                       evidence=Ev(loc="para8", quote="25% deposit with order"), confidence=0.9),
              bl.XRisk(category="other", severity="major", title="Invented clause", detail="Not in the bid.",
                       evidence=Ev(loc="para3", quote="Prices include a 15% volume discount"), confidence=0.9)],
}


class FakeLLM:
    async def structured(self, tracker, *, purpose, schema, **kw):
        key = next((k for k in EXTRACT if k in purpose), None)
        if schema is bl.XScope:
            return SCOPE
        if schema is bl.XBid:
            return EXTRACT[key]
        if schema is bl.XCoverageList:
            covered = {c.scope_id for c in COVERAGE[key]}
            rest = [cov(f"S-{i:02d}", "included") for i in range(1, 13) if f"S-{i:02d}" not in covered]
            return bl.XCoverageList(coverage=COVERAGE[key] + rest)
        if schema is bl.XRiskList:
            return bl.XRiskList(risks=RISKS.get(key, []))
        if schema is bl.XNarrative:
            return bl.XNarrative(rationale=["Summit Ridge Power has the lowest leveled total of $4,769,000.",
                                            "It is cheaper by $999,999 than anyone."],  # second line has an invented number
                                 conditions_before_award=["Confirm Modbus TCP"], clarifications=[])
        raise AssertionError(purpose)


def run():
    return asyncio.run(bl.level_bids([D / b for b in BIDS], scope_file=D / "RFQ-ALPHA-262300_480V_Switchgear.pdf", llm=FakeLLM()))


def test_leveling_math_and_award():
    r = run()
    by = {b.vendor.split()[0]: b for b in r.bids}
    assert by["Northgate"].leveled_total == 4_881_000
    assert by["Ridgeline"].leveled_total == 4_855_500
    assert by["Castellan"].leveled_total == 4_831_000
    assert by["Brightwater"].leveled_total == 4_935_000
    assert by["Summit"].leveled_total == 4_769_000
    # Castellan's line items add up to 4,812,000, not the stated 4,780,000
    assert any(f.category == "arithmetic" for f in by["Castellan"].findings)
    # Brightwater cannot deliver by the required on-site date; Ridgeline might not
    assert any(f.category == "lead_time" and f.severity == "critical" for f in by["Brightwater"].findings)
    assert any(f.category == "lead_time" and f.severity == "major" for f in by["Ridgeline"].findings)
    assert any(f.category == "lead_time" and f.severity == "minor" for f in by["Castellan"].findings)
    assert any(f.category == "validity" for f in by["Ridgeline"].findings)
    assert any(f.category == "validity" for f in by["Castellan"].findings)
    # the "Total" row the model wrongly listed as a line item is dropped
    assert all(not li.description.lower().startswith("total") for li in by["Ridgeline"].line_items)
    # an invented clause is demoted, not trusted
    invented = [f for f in by["Summit"].findings if f.title == "Invented clause"][0]
    assert invented.severity == "minor" and not invented.citations[0].verified
    rec = r.recommendation
    assert rec.recommended_vendor == "Summit Ridge Power"
    assert rec.human_review.required
    assert abs(rec.margin_to_runner_up_pct - 1.3) < 0.01
    assert rec.rationale == ["Summit Ridge Power has the lowest leveled total of $4,769,000."]


def test_award_stress_test():
    st = run().stress_test
    assert st is not None and st.recommended_bid_id.startswith("bid-e")
    by = {s.vendor.split()[0]: s for s in st.bids}
    # gap plugs swing between the lowest and highest price any other bidder charged
    assert (by["Summit"].low, by["Summit"].mid, by["Summit"].high) == (4_762_000, 4_769_000, 4_776_000)
    # Castellan's arithmetic gap can go either way: stated total (low) or line-item sum (high)
    assert by["Castellan"].low == 4_797_000
    # Summit's worst case is still below Castellan's best case, so the award holds on price
    assert st.holds_across_gap_prices is True
    gap = next(c for c in st.checks if c.kind == "gap_prices")
    assert gap.value == 21_000
    # the 25% deposit (read from the verified quote) erases the $62,000 lead at about 8.1% a year
    dep = next(c for c in st.checks if c.kind == "deposit_cost")
    assert abs(dep.value - 8.07) < 0.01
    # bids set aside for critical issues would not win even if the issue were fixed
    assert all(c.holds for c in st.checks if c.kind == "critical_resolved")

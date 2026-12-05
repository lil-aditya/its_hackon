"""Package check on Project Alpha, replaying the real model answers saved in demo_cache (no API key needed).

The cross-check itself is pure code: bid scope lines are linked to spec requirements by shared technical
terms, and the conflicts are classified from the two reports' statuses.
"""

import asyncio
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
S = ROOT / "samples" / "project_alpha"


@pytest.fixture()
def package(monkeypatch):
    monkeypatch.setenv("PLUMBLINE_REPLAY_ONLY", "1")
    monkeypatch.setenv("PLUMBLINE_CACHE_DIR", str(ROOT / "demo_cache"))
    from plumbline.specialists.bid_leveling import level_bids
    from plumbline.specialists.compliance import check_submittal
    from plumbline.specialists.delivery_risk import assess_delivery_risk
    from plumbline.specialists.package_check import check_package

    B, C, D = S / "switchgear_bids", S / "spec_compliance", S / "delivery_risk"
    bids = ["Bid_A_Northgate_Electrical_Supply.pdf", "Bid_B_Ridgeline_Switchgear.pdf", "Bid_C_Castellan_Power_Products.pdf",
            "Bid_D_Brightwater_Electric_BidForm.xlsx", "Bid_E_Summit_Ridge_Power.docx"]

    async def go():
        return await asyncio.gather(
            level_bids([B / b for b in bids], scope_file=B / "RFQ-ALPHA-262300_480V_Switchgear.pdf"),
            check_submittal(C / "Spec_26_23_00_LV_Switchgear.pdf", [C / "Submittal_E_Summit_Ridge_SYN-SRX.pdf"]),
            check_submittal(C / "Spec_26_23_00_LV_Switchgear.pdf", [C / "Submittal_A_Northgate_SYN-NG4000.pdf"]),
            assess_delivery_risk(D / "Project_Alpha_Schedule_Export.csv", D / "Project_Alpha_Open_POs.xlsx",
                                 sorted((D / "vendor_updates").glob("*.txt")), as_of="2027-06-15", project="Project Alpha"),
        )

    lev, sub_e, sub_a, dr = asyncio.run(go())
    return check_package(lev, [sub_e, sub_a], dr)


def test_cross_findings(package):
    p = package
    assert p.vendor == "Summit Ridge Power" and p.verdict_level == "hold"
    by_kind = {}
    for f in p.findings:
        by_kind.setdefault(f.kind, []).append(f)
    # SPDs were priced as included, but the product is 160 kA against a 200 kA spec
    spd = next(f for f in by_kind["hidden_gap"] if f.scope_id == "S-04")
    assert {"spd", "surge"} <= set(spd.linked_by) and "160 kA" in spd.detail
    # the bid's open Modbus and warranty conditions are confirmed by the product data
    assert {f.scope_id for f in by_kind["condition_confirmed"]} == {"S-03", "S-12"}
    assert "modbus" in next(f for f in by_kind["condition_confirmed"] if f.scope_id == "S-03").linked_by
    # metering accuracy (0.5 vs 0.2) is a new deviation, not the Modbus condition the bid raised
    assert any(f.scope_id == "S-03" and "0.5" in f.detail for f in by_kind["hidden_gap"])
    # deviations the bid never mentioned, e.g. no arc-resistant construction
    assert "Arc-resistant" in by_kind["unflagged_deviation"][0].detail
    # the resubmittal runs against the switchgear PO's 28 days of float on the critical path
    assert "28 days" in by_kind["resubmittal_float"][0].title
    # Northgate's product is closer to the spec, for $112,000 more
    alt = p.alternatives[0]
    assert alt.vendor.startswith("Northgate") and alt.delta_vs_recommended == 112_000 and alt.deviations == 1
    # every cross finding cites its sources, and every citation was verified upstream
    for f in p.findings:
        assert f.citations and all(c.verified for c in f.citations)

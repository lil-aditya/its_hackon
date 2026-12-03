"""Delivery-risk math on the Project Alpha sample, with the model replaced by fixed answers.

This checks the deterministic part: parsing, critical path, float, p50/p90 and project delay.
"""

import asyncio
from datetime import date
from pathlib import Path

from plumbline.specialists import delivery_risk as dr
from plumbline.specialists.common import Ev

ROOT = Path(__file__).resolve().parent.parent / "samples" / "project_alpha" / "delivery_risk"


class FakeLLM:
    async def structured(self, tracker, *, purpose, schema, **kw):
        if schema is dr.XColumnMaps:
            return dr.XColumnMaps(
                schedule=dr.XScheduleCols(activity_id="Activity ID", name="Activity Name", duration="Original Duration (cd)",
                                          start="Start", finish="Finish", predecessors="Predecessors", tags="Equipment Tags", total_float=None),
                pos=dr.XPOCols(po_number="PO Number", line="Line", description="Description", vendor="Vendor", tags="Tags",
                               promised_date="Promised Delivery to Site", status="Status", last_confirmation="Last Vendor Confirmation"),
                duration_unit="calendar_days",
            )
        if schema is dr.XSignals:
            if "Ironwood" in purpose:
                return dr.XSignals(signals=[dr.XSignal(po_number="PO-2302", tags=["GEN-1", "GEN-2", "GEN-3", "GEN-4"], item_text="generators",
                                                       kind="slip", new_delivery_date="2027-11-19", summary="Engine allocation cut",
                                                       evidence=Ev(loc="L7", quote="Revised delivery to site for GEN-1 through GEN-4 is now 2027-11-19."))])
            if "Coldbrook" in purpose:
                return dr.XSignals(signals=[dr.XSignal(po_number="PO-2303", tags=["XFMR-T2"], item_text="T2", kind="test_failure",
                                                       new_delivery_date="2027-10-25", summary="T2 failed impulse test",
                                                       evidence=Ev(loc="L5-6", quote="arrives at site 2027-10-25"))])
            if "Polar" in purpose:
                return dr.XSignals(signals=[dr.XSignal(po_number="PO-2305", tags=["CH-3", "CH-4"], item_text="CH-3/4", kind="partial_shipment",
                                                       new_delivery_date="2027-10-22", summary="Compressor shortage",
                                                       evidence=Ev(loc="L5-6", quote="CH-3 and CH-4 will arrive at site on 2027-10-22."))])
            return dr.XSignals(signals=[dr.XSignal(po_number="PO-2304", tags=[], item_text="UPS", kind="on_track",
                                                   new_delivery_date="2027-09-24", summary="On schedule",
                                                   evidence=Ev(loc="L5-6", quote="delivery to site remains 2027-09-24"))])
        if schema is dr.XLinks:
            return dr.XLinks(links=[dr.XLink(po_key="PO-2306/1", activity_id="A6100", confidence=0.9, reasoning="CRAH install"),
                                    dr.XLink(po_key="PO-2307/1", activity_id="A2050", confidence=0.9, reasoning="busway install")])
        raise AssertionError(f"unexpected call {purpose}")


def run():
    updates = sorted((ROOT / "vendor_updates").iterdir())
    return asyncio.run(dr.assess_delivery_risk(ROOT / "Project_Alpha_Schedule_Export.csv", ROOT / "Project_Alpha_Open_POs.xlsx",
                                               updates, as_of="2027-06-15", project="Project Alpha", llm=FakeLLM()))


def test_delivery_risk_cpm():
    r = run()
    by = {i.item_id: i for i in r.items}
    assert r.baseline_finish == date(2028, 1, 10)
    gen = by["PO-2302/1"]
    assert gen.risk_level == "critical" and gen.project_delay_days_p50 == 7
    assert gen.project_delay_days_p90 == 28  # +21 day slip buffer
    xf = by["PO-2303/1"]
    assert xf.risk_level == "high" and xf.float_days == 7 and xf.project_delay_days_p50 == 0 and xf.project_delay_days_p90 == 21
    ch = by["PO-2305/1"]
    assert ch.risk_level == "medium" and ch.float_days == 21
    assert by["PO-2304/1"].risk_level == "low"
    assert by["PO-2301/1"].risk_level == "low" and by["PO-2301/1"].float_days == 28
    assert by["PO-2306/1"].link_method == "model_match" and by["PO-2306/1"].linked_activities == ["A6100"]
    assert r.projected_finish_p50 == date(2028, 1, 17)
    assert r.items[0].item_id == "PO-2302/1"
    assert all(s.citation.verified for i in r.items for s in i.signals if s.citation and s.kind != "stale_confirmation")

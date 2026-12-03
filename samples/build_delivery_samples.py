"""Generate the synthetic Project Alpha schedule, purchase-order log and vendor updates.

The schedule's dates are computed with a forward pass over the logic below, so the file is
internally consistent the way a scheduler's export would be. Calendar days, finish-to-start links.
All vendors are fictional.

Run:  uv run python samples/build_delivery_samples.py
"""

from __future__ import annotations

import csv
from datetime import date, timedelta
from pathlib import Path

import openpyxl
from openpyxl.styles import Font

OUT = Path(__file__).parent / "project_alpha" / "delivery_risk"
NTP = date(2027, 1, 11)

# id, name, duration (calendar days), predecessors, equipment tags
ACTIVITIES = [
    ("A1000", "Notice to proceed", 0, [], ""),
    ("A1100", "Electrical rooms ready for equipment", 266, ["A1000"], ""),
    ("A1150", "Generator yard and transformer pads complete", 252, ["A1000"], ""),
    ("A1200", "Mechanical yard and roof steel ready", 259, ["A1000"], ""),
    ("A2000", "Set switchgear lineups", 14, ["A1100"], "SWGR-1A;SWGR-1B;SWGR-2A;SWGR-2B"),
    ("A2050", "Install 480 V busway, switchgear to UPS rooms", 10, ["A2000"], ""),
    ("A2100", "Terminate and test switchgear", 21, ["A2000"], "SWGR-1A;SWGR-1B;SWGR-2A;SWGR-2B"),
    ("A3000", "Set standby generators", 10, ["A1150"], "GEN-1;GEN-2;GEN-3;GEN-4"),
    ("A3100", "Generator start-up and load bank testing", 14, ["A3000", "A2100"], "GEN-1;GEN-2;GEN-3;GEN-4"),
    ("A4000", "Set UPS modules", 10, ["A1100"], "UPS-1A;UPS-1B;UPS-2A;UPS-2B"),
    ("A4100", "UPS start-up", 7, ["A4000", "A2100", "A2050"], "UPS-1A;UPS-1B;UPS-2A;UPS-2B"),
    ("A5000", "Set utility transformers", 7, ["A1150"], "XFMR-T1;XFMR-T2"),
    ("A5100", "Utility energization, permanent power", 14, ["A5000", "A2100"], "XFMR-T1;XFMR-T2"),
    ("A6000", "Set chillers", 10, ["A1200"], "CH-1;CH-2;CH-3;CH-4"),
    ("A6100", "Install CRAH units", 21, ["A1100"], ""),
    ("A6200", "Mechanical start-up", 14, ["A6000", "A6100", "A5100"], ""),
    ("A7000", "Level 3 functional testing", 21, ["A3100", "A4100", "A6200"], ""),
    ("A7100", "Level 5 integrated systems testing", 14, ["A7000"], ""),
    ("A7200", "Substantial completion", 0, ["A7100"], ""),
]


def forward_pass():
    es, ef = {}, {}
    for aid, _, dur, preds, _ in ACTIVITIES:
        start = max((ef[p] for p in preds), default=NTP)
        es[aid], ef[aid] = start, start + timedelta(days=dur)
    return es, ef


def build_schedule() -> None:
    es, ef = forward_pass()
    with open(OUT / "Project_Alpha_Schedule_Export.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Activity ID", "Activity Name", "Original Duration (cd)", "Start", "Finish", "Predecessors", "Equipment Tags"])
        for aid, name, dur, preds, tags in ACTIVITIES:
            w.writerow([aid, name, dur, es[aid].isoformat(), ef[aid].isoformat(), ";".join(preds), tags])


PO_LINES = [
    ("PO-2301", 1, "480 V switchgear lineups (4), 4000 A, 100 kA", "Summit Ridge Power", "SWGR-1A;SWGR-1B;SWGR-2A;SWGR-2B", "2027-09-06", "Drawings approved, in production"),
    ("PO-2302", 1, "2.5 MW diesel standby generators (4)", "Ironwood Gensets", "GEN-1;GEN-2;GEN-3;GEN-4", "2027-09-13", "In production"),
    ("PO-2303", 1, "2500 kVA pad-mount utility transformers (2)", "Coldbrook Transformer Works", "XFMR-T1;XFMR-T2", "2027-08-30", "Factory testing"),
    ("PO-2304", 1, "UPS modules, 1.2 MW (4)", "Brightline Power Conversion", "UPS-1A;UPS-1B;UPS-2A;UPS-2B", "2027-09-24", "In production"),
    ("PO-2305", 1, "Air-cooled chillers, 500 ton (4)", "Polar Ridge HVAC", "CH-1;CH-2;CH-3;CH-4", "2027-09-01", "In production"),
    ("PO-2306", 1, "Computer room air handlers, 120 kW (24)", "Fernhill Air Systems", "", "2027-09-27", "Order acknowledged"),
    ("PO-2307", 1, "480 V copper busway runs, switchgear to UPS rooms", "Granite Busway", "", "2027-10-01", "Submittal approved"),
]


def build_pos() -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Open POs"
    ws.append(["Project Alpha - open equipment purchase orders (synthetic, fictional vendors)"])
    ws.append([])
    ws.append(["PO Number", "Line", "Description", "Vendor", "Tags", "Promised Delivery to Site", "Status", "Last Vendor Confirmation"])
    for row in PO_LINES:
        ws.append(list(row) + ["2027-05-28"])
    for c in ws[3]:
        c.font = Font(bold=True)
    for col, wdt in zip("ABCDEFGH", (12, 6, 52, 30, 34, 24, 34, 24)):
        ws.column_dimensions[col].width = wdt
    wb.save(OUT / "Project_Alpha_Open_POs.xlsx")


UPDATES = {
    "2027-06-09_Ironwood_Gensets_update.txt": """From: Project Manager, Ironwood Gensets (fictional)
To: Halcyon Build Partners procurement
Date: 2027-06-09
Subject: PO-2302 Project Alpha generators - revised delivery

Hello,

Our engine supplier has cut our allocation for Q3, and the four 2.5 MW units on PO-2302 are affected.

Revised delivery to site for GEN-1 through GEN-4 is now 2027-11-19. We are working to recover this date and will update you by June 30.

Regards,
Ironwood Gensets project management
""",
    "2027-06-11_Coldbrook_Transformer_update.txt": """From: Coldbrook Transformer Works (fictional)
Date: 2027-06-11
Subject: PO-2303 - test result on unit T2

Unit XFMR-T1 passed all factory tests and is ready to ship.

Unit XFMR-T2 failed its lightning impulse test on 2027-06-07. The winding will be inspected and repaired, then the full test
sequence repeated. Our current estimate is that T2 ships 2027-10-18 and arrives at site 2027-10-25. We will confirm after teardown.
""",
    "2027-06-12_Polar_Ridge_Chillers_update.txt": """From: Polar Ridge HVAC (fictional)
Date: 2027-06-12
Subject: PO-2305 chillers - partial shipment

Because of a compressor shortage we plan to ship CH-1 and CH-2 on the original date (arriving 2027-09-01).
CH-3 and CH-4 will arrive at site on 2027-10-22.
""",
    "2027-06-14_Brightline_UPS_update.txt": """From: Brightline Power Conversion (fictional)
Date: 2027-06-14
Subject: PO-2304 status

Project Alpha UPS modules UPS-1A, UPS-1B, UPS-2A and UPS-2B are on schedule. Factory witness test is booked for 2027-08-30 and
delivery to site remains 2027-09-24.
""",
}


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "vendor_updates").mkdir(exist_ok=True)
    build_schedule()
    build_pos()
    for name, text in UPDATES.items():
        (OUT / "vendor_updates" / name).write_text(text, encoding="utf-8")
    es, ef = forward_pass()
    print("Substantial completion (baseline):", ef["A7200"])
    print("Wrote:", *sorted(str(p.relative_to(OUT)) for p in OUT.rglob("*") if p.is_file()), sep="\n  ")

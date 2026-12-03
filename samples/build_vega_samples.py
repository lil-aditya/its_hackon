"""Held-out test set: Project Vega, 11 kV HT panel bids in INR, with no RFQ.

Written in the style of Indian techno-commercial offers (ex-works / F.O.R. site, GST extra, IEEMA
price variation, advance payment terms) to check the agents on documents unlike the ones they were
developed against. All companies are fictional. PDFs use "Rs." because the PDF base fonts have no
rupee glyph.

Run:  uv run python samples/build_vega_samples.py
"""

from __future__ import annotations

from pathlib import Path

import docx
import openpyxl
from openpyxl.styles import Font
from reportlab.platypus import Paragraph, Spacer

from build_bid_samples import BODY, FOOTER, H1, H2, SMALL, _pdf, _table

OUT = Path(__file__).parent / "project_vega" / "ht_panel_bids"


def P(t, s=BODY):
    return Paragraph(t, s)


def build_v1() -> None:
    s = [
        P("VAYU SWITCHGEAR WORKS (fictional)", H1),
        P("Techno-commercial offer VSW/HT/2026/1187 &nbsp; Date: 24-Nov-2026<br/>"
          "Kind attn: Purchase Head, Project Vega data centre, Navi Mumbai<br/>"
          "Sub: 11 kV indoor VCB switchboard, 14 panels (2 incomers, 1 bus coupler, 11 outgoing feeders), 25 kA for 3 s"),
        Spacer(1, 6),
        P("Price schedule (excluding GST)", H2),
        _table([
            ["Sr", "Description", "Amount (Rs.)"],
            ["1", "Supply of 11 kV VCB switchboard, 14 panels with numerical relays, type-tested design", "2,46,40,000"],
            ["2", "Erection, testing and commissioning (ETC)", "9,80,000"],
            ["3", "Mandatory spares as per enclosed list", "6,20,000"],
            ["4", "Cable termination kits (heat-shrink) for 14 panels", "2,10,000"],
            ["5", "Operator training, 2 days at site", "Included"],
            ["", "Total offer value (ex-works Pune)", "2,64,50,000"],
        ], [0.4, 4.9, 1.6], money_cols=(2,)),
        P("Commercial terms", H2),
        P("1. Prices are ex-works Pune. Freight and transit insurance: extra at actuals.<br/>"
          "2. GST: extra at 18%.<br/>"
          "3. Validity: 30 days from the date of offer.<br/>"
          "4. Delivery: 16-18 weeks from the date of techno-commercially clear PO and receipt of advance.<br/>"
          "5. Payment: 30% advance with PO, 60% against proforma invoice before dispatch, 10% after commissioning.<br/>"
          "6. Warranty: 18 months from supply or 12 months from commissioning, whichever is earlier."),
        P("7. Price variation: prices are subject to the IEEMA price variation clause, base date the date of this offer, without any ceiling.", SMALL),
        Spacer(1, 8),
        P("For Vayu Switchgear Works, Sales Manager (western region)"),
        P(FOOTER, SMALL),
    ]
    _pdf(OUT / "Vega_Offer_1_Vayu_Switchgear.pdf", s)


def build_v2() -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Price Schedule"
    ws.append(["Tarang Electro Systems (fictional) - Price bid for Project Vega 11 kV HT panels, Ref TES/Q/4471"])
    ws.append([])
    ws.append(["Sr", "Description", "Qty", "Unit Rate (Rs.)", "Amount (Rs.)", "Remarks"])
    rows = [
        (1, "Incomer panel, 11 kV, 1250 A VCB, 25 kA 3 s, numerical relay", 2, 2210000, 4420000, ""),
        (2, "Bus coupler panel, 1250 A VCB", 1, 1980000, 1980000, ""),
        (3, "Outgoing feeder panel, 630 A VCB, numerical relay", 11, 1640000, 18040000, ""),
        (4, "Freight and transit insurance, F.O.R. Navi Mumbai site", 1, 360000, 360000, ""),
        (5, "Erection, testing and commissioning", 1, 1150000, 1150000, ""),
        (6, "Operator training", 1, 120000, 120000, "1 day"),
        (7, "Mandatory spares", "", "", "", "Not included"),
    ]
    for r in rows:
        ws.append(list(r))
    ws.append(["", "Total (excluding GST)", "", "", 26070000, ""])
    for c in ws[3]:
        c.font = Font(bold=True)
    ws.column_dimensions["B"].width = 58
    t = wb.create_sheet("Commercial Terms")
    t.append(["Term", "Our offer"])
    for row in [
        ("GST", "Extra at 18%"),
        ("Price basis", "Firm, no price variation"),
        ("Validity", "90 days"),
        ("Delivery", "20 weeks from PO"),
        ("Payment", "10% advance against bank guarantee, 80% against dispatch documents, 10% after commissioning"),
        ("Warranty", "18 months from supply or 12 months from commissioning"),
        ("Note", "Synthetic sample document - fictional company, prepared for testing Plumbline"),
    ]:
        t.append(list(row))
    t.column_dimensions["B"].width = 80
    wb.save(OUT / "Vega_Offer_2_Tarang_Electro.xlsx")


def build_v3() -> None:
    d = docx.Document()
    d.add_heading("Meghdoot Power Controls (fictional) - Offer MPC/26/HT/302", level=1)
    d.add_paragraph("Date 27 November 2026. To the Purchase Department, Project Vega, Navi Mumbai.")
    d.add_paragraph("We are pleased to offer our MPC-11 series 11 kV VCB switchboard comprising 2 incomers, 1 bus coupler and 11 outgoing feeders.")
    tbl = d.add_table(rows=1, cols=2)
    tbl.style = "Table Grid"
    tbl.rows[0].cells[0].text, tbl.rows[0].cells[1].text = "Item", "Price (Rs.)"
    for a, b in [
        ("Supply of 14 panels F.O.R. Navi Mumbai site, including freight and transit insurance, with mandatory spares as per list", "2,71,50,000"),
        ("Erection, testing and commissioning", "8,90,000"),
        ("Total offer value excluding GST", "2,80,40,000"),
    ]:
        r = tbl.add_row().cells
        r[0].text, r[1].text = a, b
    d.add_heading("Terms", level=2)
    for line in [
        "GST extra as applicable (presently 18%).",
        "Prices are firm till delivery.",
        "Delivery: 14-16 weeks from receipt of PO.",
        "Payment: 20% advance, balance against dispatch.",
        "Validity of offer: 60 days.",
        "Exclusions: cable termination kits and earthing are excluded from our scope.",
        "Warranty: 18 months from supply or 12 months from commissioning, whichever is earlier.",
    ]:
        d.add_paragraph(line)
    d.add_paragraph(FOOTER)
    d.save(OUT / "Vega_Offer_3_Meghdoot_Power.docx")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    build_v1()
    build_v2()
    build_v3()
    print("Wrote:", *sorted(p.name for p in OUT.iterdir()), sep="\n  ")

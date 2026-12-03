"""Generate the synthetic Project Alpha 480 V switchgear bid package.

Everything here is fictional: companies, people, products and prices were written by the
Plumbline team to test the agents. Each bid is laid out differently (itemized PDF, terms-heavy
PDF, narrative letter, Excel bid form, Word quote) and hides different, realistic problems, so
the leveling agent has to read like an estimator, not pattern-match one template.

Run:  uv run python samples/build_bid_samples.py
"""

from __future__ import annotations

from pathlib import Path

import docx
import openpyxl
from docx.shared import Pt
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path(__file__).parent / "project_alpha" / "switchgear_bids"
FOOTER = "SYNTHETIC SAMPLE DOCUMENT - fictional companies, people and products, prepared for testing Plumbline."

ss = getSampleStyleSheet()
H1 = ParagraphStyle("h1", parent=ss["Heading1"], fontSize=15, spaceAfter=6)
H2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=11.5, spaceBefore=8, spaceAfter=4)
BODY = ParagraphStyle("body", parent=ss["BodyText"], fontSize=9.5, leading=12.5)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=7.2, leading=9)


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica-Oblique", 7)
    canvas.setFillColor(colors.grey)
    canvas.drawString(0.75 * inch, 0.5 * inch, FOOTER)
    canvas.drawRightString(7.75 * inch, 0.5 * inch, f"Page {doc.page}")
    canvas.restoreState()


def _pdf(path: Path, story: list) -> None:
    doc = SimpleDocTemplate(str(path), pagesize=LETTER, leftMargin=0.75 * inch, rightMargin=0.75 * inch,
                            topMargin=0.7 * inch, bottomMargin=0.8 * inch, title=path.stem)
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)


def P(text: str, style=BODY):
    return Paragraph(text, style)


def _table(rows: list[list[str]], widths: list[float], money_cols: tuple[int, ...] = ()) -> Table:
    t = Table(rows, colWidths=[w * inch for w in widths], repeatRows=1)
    style = [
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.5),
        ("FONT", (0, 1), (-1, -1), "Helvetica", 8.5),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EDF3")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9AA5B1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    for c in money_cols:
        style.append(("ALIGN", (c, 1), (c, -1), "RIGHT"))
    t.setStyle(TableStyle(style))
    return t


# --------------------------------------------------------------------------- RFQ


def build_rfq() -> None:
    s = [
        P("Halcyon Build Partners (synthetic general contractor)", SMALL),
        P("Request for Quotation RFQ-ALPHA-262300", H1),
        P("<b>Project:</b> Project Alpha, Data Hall Building 1 (36 MW critical IT load)<br/>"
          "<b>Package:</b> 26 23 00 Low-Voltage Switchgear, 480Y/277 V<br/>"
          "<b>Issued:</b> 2026-11-09 &nbsp;&nbsp; <b>Bids due:</b> 2026-11-30 &nbsp;&nbsp; <b>Anticipated award:</b> 2027-01-11<br/>"
          "<b>Buyer:</b> Procurement Manager, Halcyon Build Partners"),
        Spacer(1, 6),
        P("1. Instructions", H2),
        P("1.1 Quote the complete scope in Section 2 as a single lump-sum base bid, with the price breakdown requested in Section 4. "
          "Any item not included must be listed as an exclusion. Items not listed as exclusions will be treated as included."),
        P("1.2 Equipment shall comply with Specification Section 26 23 00 (issued with this RFQ) and the single-line diagrams E-601 to E-604."),
        P("1.3 Required on site (ROS) date for all four switchgear lineups: <b>2027-10-04</b>. Quote lead time in weeks after receipt of order (ARO). "
          "If your lead time runs from approved drawings, say so and state when drawings will be submitted. Halcyon will return drawings within 2 weeks of receipt."),
        P("2. Scope of supply", H2),
        _table([
            ["Item", "Description", "Qty"],
            ["S-01", "480Y/277 V, 4000 A, 100 kA low-voltage metal-enclosed switchgear lineups SWGR-1A, SWGR-1B, SWGR-2A, SWGR-2B per E-601 to E-604", "4 lineups"],
            ["S-02", "Draw-out low-voltage power circuit breakers with LSIG electronic trip units and energy-reducing maintenance switching (ERMS)", "Per one-lines"],
            ["S-03", "Revenue-grade power metering at mains (accuracy class 0.2) and feeder metering, Modbus TCP to the EPMS", "Lot"],
            ["S-04", "Surge protective devices (SPD) on each main bus", "4"],
            ["S-05", "Witnessed factory acceptance test (2 days, up to 3 owner representatives)", "1"],
            ["S-06", "Freight, delivered DDP jobsite, Manassas VA, including unloading supervision", "Lot"],
            ["S-07", "Factory-authorized field start-up and testing to NETA ATS", "Lot"],
            ["S-08", "Short-circuit, protective device coordination and arc flash study (IEEE 1584-2018) with labels", "1"],
            ["S-09", "Submittals, record drawings and O&amp;M manuals (electronic)", "Lot"],
            ["S-10", "Spare parts: one spare breaker of each frame size and one spare trip unit of each type", "Lot"],
            ["S-11", "On-site owner training, 8 hours, recorded", "8 h"],
            ["S-12", "Warranty: 24 months from energization or 30 months from shipment, whichever occurs first", "-"],
        ], [0.55, 5.35, 1.0]),
        P("3. Commercial terms", H2),
        P("3.1 Prices shall remain firm for <b>90 days</b> from the bid due date. <b>Escalation clauses will not be accepted.</b>"),
        P("3.2 Payment: Net 30 days from delivery. No advance deposits."),
        P("3.3 Sales tax: exclude (project holds a resale/exemption certificate). All prices in USD."),
        P("3.4 Liquidated damages for late delivery may be negotiated at award."),
        P("4. Price breakdown required", H2),
        P("Provide prices for: each switchgear lineup; factory test; freight; field start-up and testing; studies; spare parts; training; "
          "and project management/documentation. Alternates may be offered separately and must not be included in the base bid."),
    ]
    _pdf(OUT / "RFQ-ALPHA-262300_480V_Switchgear.pdf", s)


# --------------------------------------------------------------------------- Bid A: clean itemized PDF


def build_bid_a() -> None:
    rows = [
        ["Item", "Description", "Price (USD)"],
        ["1", "SWGR-1A 480Y/277 V 4000 A 100 kA lineup, LVPCB draw-out, LSIG + ERMS, metering, SPD", "$1,128,000.00"],
        ["2", "SWGR-1B (as item 1)", "$1,128,000.00"],
        ["3", "SWGR-2A (as item 1)", "$1,128,000.00"],
        ["4", "SWGR-2B (as item 1)", "$1,128,000.00"],
        ["5", "Witnessed factory acceptance test, 2 days", "$14,500.00"],
        ["6", "Freight DDP jobsite Manassas VA incl. unloading supervision", "$62,000.00"],
        ["7", "Field start-up and NETA ATS testing", "$96,000.00"],
        ["8", "Submittals, record drawings, O&M manuals", "Included"],
        ["9", "Spare parts per RFQ S-10", "$71,000.00"],
        ["10", "Owner training, 8 hours, recorded", "$8,500.00"],
        ["11", "Project management and documentation", "$98,500.00"],
        ["", "TOTAL BASE BID", "$4,862,500.00"],
    ]
    t = _table(rows, [0.5, 4.9, 1.5], money_cols=(2,))
    t.setStyle(TableStyle([("FONT", (0, -1), (-1, -1), "Helvetica-Bold", 9)]))
    s = [
        P("NORTHGATE ELECTRICAL SUPPLY", H1),
        P("Quotation NES-Q-88412 &nbsp;&nbsp; Date: 2026-11-28 &nbsp;&nbsp; To: Halcyon Build Partners, re RFQ-ALPHA-262300"),
        Spacer(1, 8),
        P("Northgate is pleased to quote the 480 V switchgear package for Project Alpha per RFQ-ALPHA-262300 and Specification 26 23 00."),
        P("Base bid breakdown", H2),
        t,
        P("Alternates (not included in base bid)", H2),
        _table([["Alt", "Description", "Price (USD)"],
                ["ALT-1", "Short-circuit, coordination and arc flash study (IEEE 1584-2018) with labels", "ADD $18,500.00"]],
               [0.6, 4.8, 1.5], money_cols=(2,)),
        P("Commercial terms", H2),
        P("Lead time: 32-34 weeks ARO. Pricing firm for 90 days from 2026-11-30. Payment Net 30 from delivery. "
          "Warranty: 24 months from energization or 30 months from shipment, whichever occurs first. Sales tax excluded."),
        P("Exclusions", H2),
        P("1. Arc flash study (offered as ALT-1). 2. Installation, rigging into rooms and cable terminations (by electrical contractor). 3. Sales tax."),
        Spacer(1, 10),
        P("Regards,<br/>J. Okafor, Inside Sales, Northgate Electrical Supply (fictional)"),
    ]
    _pdf(OUT / "Bid_A_Northgate_Electrical_Supply.pdf", s)


# --------------------------------------------------------------------------- Bid B: lowest base, buried terms


def build_bid_b() -> None:
    s = [
        P("RIDGELINE SWITCHGEAR CO.", H1),
        P("Proposal RSC-2611-0457 &nbsp;&nbsp; 2026-11-29 &nbsp;&nbsp; Project Alpha, 480 V LV Switchgear"),
        Spacer(1, 6),
        P("Thank you for the opportunity. Ridgeline offers four lineups of our SYN-RS4000 metal-enclosed switchgear, UL 1558 listed, "
          "built to the attached one-lines."),
        P("Pricing summary", H2),
        _table([
            ["Description", "Amount"],
            ["Switchgear lineups SWGR-1A, 1B, 2A, 2B (4) incl. breakers, LSIG/ERMS trip units, metering, SPD", "$4,436,000"],
            ["Short-circuit / coordination / arc flash study with labels", "$21,000"],
            ["Submittals and O&M documentation", "Included"],
            ["Owner training, 8 hours", "$9,000"],
            ["Project management", "$149,000"],
            ["Total", "$4,615,000"],
        ], [5.3, 1.6], money_cols=(1,)),
        P("Delivery", H2),
        P("Shipment 36-40 weeks ARO. Shipping point: our factory. Factory production tests per UL 1558 are included; "
          "customer-witnessed testing is not included in this proposal."),
        P("Field services", H2),
        P("Start-up and field testing services are available at $2,400 per day per field engineer plus expenses and are not included in the price above."),
        PageBreak(),
        P("Terms and conditions of sale", H2),
        P("1. Validity. This proposal is valid for 30 days from the date above.", SMALL),
        P("2. Freight. Prices are FOB factory, freight prepaid and add. Freight is not included.", SMALL),
        P("3. Payment. Net 30 days from invoice. Progress billing for engineering upon drawing submittal.", SMALL),
        P("4. Price adjustment. Because of volatility in copper, aluminum and steel markets, prices are subject to adjustment "
          "at the time of release to manufacturing based on the change in published metals indices from the proposal date. "
          "There is no cap on this adjustment.", SMALL),
        P("5. Warranty. 24 months from energization or 30 months from shipment, whichever occurs first.", SMALL),
        P("6. Taxes. Sales and use taxes are excluded.", SMALL),
        P("7. Limitation of liability. Seller's liability shall not exceed the purchase price. Liquidated damages are not accepted.", SMALL),
        Spacer(1, 10),
        P("R. Lindqvist, Regional Sales Manager, Ridgeline Switchgear Co. (fictional)"),
    ]
    _pdf(OUT / "Bid_B_Ridgeline_Switchgear.pdf", s)


# --------------------------------------------------------------------------- Bid C: narrative letter, math error, fine print


def build_bid_c() -> None:
    s = [
        P("Castellan Power Products", H1),
        P("2026-11-30<br/>Halcyon Build Partners, Procurement<br/>Re: RFQ-ALPHA-262300, Project Alpha 480 V switchgear"),
        Spacer(1, 6),
        P("Dear Procurement Manager,"),
        P("Castellan is pleased to submit our lump-sum price of <b>$4,780,000.00</b> for the 480 V switchgear package. "
          "Our price includes all items in RFQ Section 2 except as noted below."),
        P("For your evaluation, our price is made up as follows: switchgear lineups SWGR-1A and SWGR-1B, two at $1,104,000.00 each, "
          "$2,208,000.00; lineups SWGR-2A and SWGR-2B, two at $1,104,000.00 each, $2,208,000.00; witnessed factory acceptance test, $12,000.00; "
          "freight delivered DDP jobsite, $58,000.00; field start-up and NETA ATS testing, $88,000.00; spare parts per S-10, $64,000.00; "
          "owner training, $6,000.00; and project management and documentation, $168,000.00."),
        P("Our lead time is 30-32 weeks after approved drawings. Approval drawings will be issued 4 weeks after receipt of order."),
        P("Payment terms are Net 30 from delivery. Our standard warranty applies: 24 months from energization or 30 months from shipment, "
          "whichever is first. This proposal remains valid for 60 days."),
        P("We look forward to supporting Project Alpha."),
        P("Sincerely,<br/>M. Ferreira, Director of Sales, Castellan Power Products (fictional)"),
        Spacer(1, 18),
        P("Notes and clarifications", H2),
        P("a) Owner training is limited to one 4-hour session; additional sessions are available on request. "
          "b) The short-circuit, coordination and arc flash study is by others. Castellan will provide breaker data for the study. "
          "c) Sales tax excluded. d) Installation and cable terminations by others.", SMALL),
    ]
    _pdf(OUT / "Bid_C_Castellan_Power_Products.pdf", s)


# --------------------------------------------------------------------------- Bid D: Excel bid form, long lead time


def build_bid_d() -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Bid Form"
    ws.append(["Brightwater Electric Supply - Bid Form for RFQ-ALPHA-262300 (fictional company)"])
    ws.append(["Proposal No.", "BES-26-7781", "Date", "2026-11-27"])
    ws.append([])
    ws.append(["Item", "Description", "Qty", "Unit", "Unit Price", "Extended Price", "Notes"])
    lines = [
        ("1", "480 V switchgear lineup SWGR-1A per E-601", 1, "ea", 1142000, 1142000, "4000 A, 100 kA"),
        ("2", "480 V switchgear lineup SWGR-1B per E-602", 1, "ea", 1142000, 1142000, ""),
        ("3", "480 V switchgear lineup SWGR-2A per E-603", 1, "ea", 1142000, 1142000, ""),
        ("4", "480 V switchgear lineup SWGR-2B per E-604", 1, "ea", 1142000, 1142000, ""),
        ("5", "Witnessed factory acceptance test", 1, "lot", 16000, 16000, "2 days"),
        ("6", "Freight DDP jobsite incl. unloading supervision", 1, "lot", 66500, 66500, ""),
        ("7", "Field start-up and NETA ATS testing", 1, "lot", 104000, 104000, ""),
        ("8", "Short-circuit, coordination and arc flash study", 1, "lot", 19500, 19500, "IEEE 1584-2018"),
        ("9", "Spare parts per S-10", 1, "lot", 78000, 78000, ""),
        ("10", "Owner training (8 hours)", 1, "lot", 10000, 10000, ""),
        ("11", "Project management, submittals, O&M manuals", 1, "lot", 73000, 73000, ""),
    ]
    for ln in lines:
        ws.append(list(ln))
    ws.append(["", "TOTAL BASE BID", "", "", "", 4935000, ""])
    for cell in ws[4]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="DDE6F0")
    ws.column_dimensions["B"].width = 52
    ws.column_dimensions["G"].width = 22

    t = wb.create_sheet("Terms")
    t.append(["Term", "Value"])
    for row in [
        ("Lead time", "44-48 weeks ARO"),
        ("Bid validity", "90 days"),
        ("Payment terms", "Net 30 from delivery"),
        ("Warranty", "24 months from energization / 30 months from shipment"),
        ("Escalation", "None - prices firm"),
        ("Sales tax", "Excluded"),
        ("Exclusions", "Installation and terminations by others"),
        ("Note", "Synthetic sample document - fictional company, prepared for testing Plumbline"),
    ]:
        t.append(list(row))
    t.column_dimensions["A"].width = 18
    t.column_dimensions["B"].width = 60
    wb.save(OUT / "Bid_D_Brightwater_Electric_BidForm.xlsx")


# --------------------------------------------------------------------------- Bid E: Word quote, deviations


def build_bid_e() -> None:
    d = docx.Document()
    st = d.styles["Normal"]
    st.font.name = "Calibri"
    st.font.size = Pt(10)
    d.add_heading("Summit Ridge Power - Quotation SRP-4471", level=1)
    d.add_paragraph("Date: 2026-11-30. To: Halcyon Build Partners. Reference: RFQ-ALPHA-262300, Project Alpha 480 V switchgear.")
    d.add_paragraph("Summit Ridge Power offers four lineups of SYN-SRX switchgear for Project Alpha as follows.")
    table = d.add_table(rows=1, cols=2)
    table.style = "Table Grid"
    table.rows[0].cells[0].text = "Description"
    table.rows[0].cells[1].text = "Price (USD)"
    for desc, price in [
        ("Switchgear lineups SWGR-1A, 1B, 2A, 2B with draw-out breakers, LSIG/ERMS trip units, metering and SPD", "4,404,000"),
        ("Witnessed factory acceptance test (2 days)", "Included at no charge"),
        ("Freight DDP jobsite Manassas VA", "60,000"),
        ("Field start-up and NETA ATS testing", "92,000"),
        ("Short-circuit, coordination and arc flash study with labels", "17,000"),
        ("Owner training, 8 hours, recorded", "7,500"),
        ("Project management, submittals and O&M manuals", "117,500"),
        ("Total base bid", "4,698,000"),
    ]:
        r = table.add_row().cells
        r[0].text, r[1].text = desc, price
    d.add_heading("Clarifications", level=2)
    d.add_paragraph("1. Power meters communicate via Modbus RTU (RS-485). A Modbus TCP gateway is not included.")
    d.add_paragraph("2. Spare parts are not included in this quotation.")
    d.add_paragraph("3. Lead time: 34 weeks ARO, firm.")
    d.add_paragraph("4. Payment terms: 25% deposit with order, balance Net 30 from delivery.")
    d.add_paragraph("5. Warranty: 12 months from shipment.")
    d.add_paragraph("6. Prices are firm for 90 days. Sales tax excluded.")
    d.add_paragraph("A. Novak, Sales Engineer, Summit Ridge Power (fictional)")
    d.add_paragraph(FOOTER)
    d.save(OUT / "Bid_E_Summit_Ridge_Power.docx")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    build_rfq()
    build_bid_a()
    build_bid_b()
    build_bid_c()
    build_bid_d()
    build_bid_e()
    print("Wrote:", *sorted(p.name for p in OUT.iterdir()), sep="\n  ")

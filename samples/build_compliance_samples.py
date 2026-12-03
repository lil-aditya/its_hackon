"""Generate the synthetic spec section and two product-data submittals for Project Alpha.

All companies, products and model numbers are fictional (model numbers start with SYN-).
Standards cited (UL 1558, UL 1066, IEEE C37.20.1, IEEE C37.20.7, ANSI C12.20, UL 1449, NFPA 70)
are real standards, referenced the way a real spec section would.

Run:  uv run python samples/build_compliance_samples.py
"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, Spacer

from build_bid_samples import BODY, H1, H2, SMALL, _pdf, _table

OUT = Path(__file__).parent / "project_alpha" / "spec_compliance"


def P(t, s=BODY):
    return Paragraph(t, s)


def build_spec() -> None:
    s = [
        P("Project Alpha, Data Hall Building 1 (synthetic project)", SMALL),
        P("SECTION 26 23 00 - LOW-VOLTAGE SWITCHGEAR", H1),
        P("PART 1 - GENERAL", H2),
        P("1.1 SUMMARY<br/>A. Section includes metal-enclosed, low-voltage power circuit breaker switchgear rated 600 V and below, "
          "lineups SWGR-1A, SWGR-1B, SWGR-2A and SWGR-2B."),
        P("1.2 REFERENCES<br/>A. UL 1558, Metal-Enclosed Low-Voltage Power Circuit Breaker Switchgear. B. IEEE C37.20.1. "
          "C. UL 1066, Low-Voltage AC and DC Power Circuit Breakers Used in Enclosures. D. IEEE C37.20.7, Guide for Testing Switchgear "
          "for Internal Arcing Faults. E. ANSI C12.20, Electricity Meters, 0.1, 0.2 and 0.5 Accuracy Classes. F. UL 1449, Surge Protective Devices. G. NFPA 70."),
        P("1.3 SUBMITTALS<br/>A. Product data: ratings, construction, breaker and trip unit data, metering, SPD data and dimensions for each lineup. "
          "B. Seismic certification. C. Warranty statement."),
        P("1.4 QUALITY ASSURANCE<br/>A. Switchgear shall be listed and labeled to UL 1558. "
          "B. Manufacturer shall hold a current ISO 9001 certification for the manufacturing facility."),
        P("1.5 WARRANTY<br/>A. Warranty shall cover materials and workmanship for 24 months from energization or 30 months from shipment, whichever occurs first."),
        P("PART 2 - PRODUCTS", H2),
        P("2.1 RATINGS<br/>"
          "A. System: 480Y/277 V, 3-phase, 4-wire, 60 Hz.<br/>"
          "B. Main bus continuous current rating: 4000 A.<br/>"
          "C. Short-circuit rating: not less than 100 kA rms symmetrical at 480 V.<br/>"
          "D. Short-time (30-cycle) withstand rating of main and tie breakers: not less than 85 kA.<br/>"
          "E. Equipment shall be rated for operation at 40 degrees C ambient without derating."),
        P("2.2 CONSTRUCTION<br/>"
          "A. Bus: copper, silver-plated at all joints and connections.<br/>"
          "B. Enclosure: NEMA 1 indoor, finished in ANSI 61 gray.<br/>"
          "C. Arc-resistant construction, tested to IEEE C37.20.7, accessibility Type 2B.<br/>"
          "D. Maximum section depth: 72 inches, to fit the electrical rooms.<br/>"
          "E. Infrared viewing windows on each bus and cable compartment.<br/>"
          "F. Bottom cable entry."),
        P("2.3 CIRCUIT BREAKERS<br/>"
          "A. Draw-out low-voltage power circuit breakers, UL 1066 listed, 100 percent rated.<br/>"
          "B. Electronic trip units, true rms sensing, with long-time, short-time, instantaneous and ground-fault (LSIG) functions.<br/>"
          "C. Energy-reducing maintenance switching per NFPA 70 Article 240.87, with local status indication.<br/>"
          "D. Main and tie breakers shall be electrically operated."),
        P("2.4 METERING<br/>"
          "A. Main breakers: revenue-grade power meters, ANSI C12.20 accuracy class 0.2.<br/>"
          "B. Meters shall communicate with the EPMS over Modbus TCP (Ethernet)."),
        P("2.5 SURGE PROTECTIVE DEVICES<br/>"
          "A. Integral SPD on each main bus, listed to UL 1449.<br/>"
          "B. Surge current rating: not less than 200 kA per phase."),
        P("2.6 SEISMIC<br/>A. Equipment shall be seismically certified to IBC 2021 with an importance factor Ip of 1.5."),
        P("PART 3 - EXECUTION", H2),
        P("3.1 FACTORY TESTING<br/>A. Perform production tests per UL 1558. B. Owner-witnessed factory acceptance test, 2 days."),
        P("3.2 FIELD TESTING<br/>A. Acceptance testing per NETA ATS by a NETA-accredited firm."),
        P("END OF SECTION 26 23 00", SMALL),
    ]
    _pdf(OUT / "Spec_26_23_00_LV_Switchgear.pdf", s)


def _datasheet(path: Path, company: str, title: str, rows: list[list[str]], notes: list[str]) -> None:
    s = [
        P(company, H1),
        P(title),
        Spacer(1, 6),
        P("Technical data", H2),
        _table([["Parameter", "Value"]] + rows, [2.6, 4.3]),
        P("Notes", H2),
        *[P(n) for n in notes],
    ]
    _pdf(path, s)


def build_submittal_e() -> None:
    rows = [
        ["Product", "SYN-SRX metal-enclosed low-voltage switchgear, lineups SWGR-1A, 1B, 2A, 2B"],
        ["Listing", "UL 1558 listed and labeled; designed to IEEE C37.20.1"],
        ["System voltage", "480Y/277 V, 3-phase, 4-wire, 60 Hz"],
        ["Main bus rating", "4000 A"],
        ["Short-circuit rating", "100 kA rms symmetrical at 480 V"],
        ["Short-time withstand (30 cycle)", "85 kA"],
        ["Ambient rating", "40 C without derating"],
        ["Bus material", "Copper, tin-plated joints"],
        ["Enclosure", "NEMA 1 indoor, ANSI 61 gray"],
        ["Section dimensions", "Width 30 in / 36 in; height 90 in; depth 80 in"],
        ["Infrared windows", "Provided on each bus and cable compartment"],
        ["Cable entry", "Top or bottom"],
        ["Circuit breakers", "SYN-SRB draw-out power circuit breakers, UL 1066 listed, 100% rated"],
        ["Trip units", "SYN-ETU3 true rms electronic trip unit, LSIG"],
        ["Maintenance mode", "Energy-reducing maintenance switch with blue status LED on breaker door"],
        ["Main and tie breaker operation", "Manually operated (electrical operator available as an option)"],
        ["Main metering", "SYN-PM50 meter, ANSI C12.20 accuracy class 0.5"],
        ["Meter communications", "Modbus RTU over RS-485"],
        ["Surge protection", "Integral SPD on each main bus, UL 1449 listed, 160 kA per phase"],
        ["Seismic", "Certified to IBC 2018, Ip = 1.5"],
        ["Quality system", "Manufacturing facility certified to ISO 9001:2015"],
        ["Warranty", "12 months from shipment"],
    ]
    _datasheet(OUT / "Submittal_E_Summit_Ridge_SYN-SRX.pdf", "Summit Ridge Power (fictional)",
               "Product data submittal for Project Alpha, Section 26 23 00. Submittal no. SRP-4471-01, 2027-01-20.", rows,
               ["Arc-resistant construction is not offered on the SYN-SRX platform.",
                "Dimensions are typical; final dimensions per approved shop drawings."])


def build_submittal_a() -> None:
    rows = [
        ["Product", "SYN-NG4000 metal-enclosed LV switchgear for Project Alpha SWGR-1A, 1B, 2A, 2B"],
        ["Standards", "UL 1558 listed and labeled; IEEE C37.20.1; arc-resistant tested to IEEE C37.20.7, Type 2B"],
        ["System", "480Y/277 V, 3-phase 4-wire, 60 Hz"],
        ["Main bus", "4000 A copper, silver-plated joints"],
        ["Short-circuit rating", "100 kA rms symmetrical @ 480 V"],
        ["Short-time withstand", "100 kA, 30 cycles"],
        ["Ambient", "Rated 40 C, no derating"],
        ["Enclosure", "NEMA 1, ANSI 61 gray"],
        ["Depth", "72 in maximum"],
        ["Infrared windows", "Optional; not included"],
        ["Cable entry", "Bottom"],
        ["Breakers", "SYN-NGB draw-out LVPCB, UL 1066, 100% rated; main and tie breakers electrically operated"],
        ["Trip units", "True rms electronic, LSIG, with energy-reducing maintenance switching and local indication"],
        ["Main metering", "Revenue grade, ANSI C12.20 class 0.2"],
        ["Communications", "Modbus TCP, Ethernet"],
        ["SPD", "Integral, UL 1449, 200 kA per phase"],
        ["Seismic", "IBC 2021, Ip 1.5"],
        ["Quality", "ISO 9001 certified plant"],
        ["Warranty", "24 months from energization or 30 months from shipment, whichever occurs first"],
    ]
    _datasheet(OUT / "Submittal_A_Northgate_SYN-NG4000.pdf", "Northgate Electrical Supply (fictional)",
               "Product data submittal, Project Alpha 26 23 00. Submittal NES-88412-01, 2027-01-18.", rows,
               ["Infrared windows can be added at the price quoted in our proposal clarifications."])


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    build_spec()
    build_submittal_e()
    build_submittal_a()
    print("Wrote:", *sorted(p.name for p in OUT.iterdir()), sep="\n  ")

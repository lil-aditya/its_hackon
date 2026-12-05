"""Command line: run a specialist and write its JSON report.

  plumbline level-bids  BID [BID ...] [--scope RFQ] [--package NAME] [-o report.json]
  plumbline check-submittal --spec SPEC --submittal FILE [FILE ...] [-o report.json]
  plumbline delivery-risk --schedule FILE --pos FILE [--updates FILE ...] [-o report.json]
  plumbline demo            (runs all three on the bundled Project Alpha sample)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path

from .config import ROOT

SAMPLES = ROOT / "samples" / "project_alpha"


def _write(report, out: str | None) -> None:
    text = report.model_dump_json(indent=2)
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(text, encoding="utf-8")
        print(f"Wrote {out}", file=sys.stderr)
    else:
        print(text)


def _summary_bids(r) -> None:
    print(f"\n{r.package}  ({len(r.bids)} bids, scope from {r.scope_source})", file=sys.stderr)
    for b in sorted(r.bids, key=lambda b: b.rank or 99):
        crit = sum(f.severity == "critical" for f in b.findings)
        major = sum(f.severity == "major" for f in b.findings)
        lv = f"{b.leveled_total:,.0f}" if b.leveled_total is not None else "n/a"
        base = f"{b.base_bid:,.0f}" if b.base_bid is not None else "n/a"
        print(f"  #{b.rank} {b.vendor:<32} base {base:>12}  leveled {lv:>12}{'' if b.leveled_total_complete else '+'}"
              f"  crit {crit} major {major}  verified {b.verification.rate:.0%}", file=sys.stderr)
    rec = r.recommendation
    print(f"  -> recommend: {rec.recommended_vendor} (confidence {rec.confidence:.2f}; human review: {rec.human_review.required})", file=sys.stderr)
    print(f"  run: {r.run.llm_calls} model calls ({r.run.cache_hits} cached), {r.run.latency_s:.1f}s, est. ${r.run.est_cost_usd:.4f}", file=sys.stderr)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="plumbline", description="Verified procurement specialist agents")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)

    lb = sub.add_parser("level-bids", help="Level bids against a scope")
    lb.add_argument("bids", nargs="+")
    lb.add_argument("--scope", help="RFQ / scope document")
    lb.add_argument("--package")
    lb.add_argument("-o", "--out")

    cs = sub.add_parser("check-submittal", help="Check a submittal against a spec section")
    cs.add_argument("--spec", required=True)
    cs.add_argument("--submittal", nargs="+", required=True)
    cs.add_argument("--package")
    cs.add_argument("-o", "--out")

    dr = sub.add_parser("delivery-risk", help="Rank late-equipment risk against the schedule")
    dr.add_argument("--schedule", required=True)
    dr.add_argument("--pos", required=True)
    dr.add_argument("--updates", nargs="*", default=[])
    dr.add_argument("--as-of")
    dr.add_argument("-o", "--out")

    sub.add_parser("demo", help="Run every specialist on the Project Alpha sample")

    a = p.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252, which can't print INR or curly quotes
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO if a.verbose else logging.WARNING, format="%(message)s")

    if a.cmd == "level-bids":
        from .specialists.bid_leveling import level_bids

        r = asyncio.run(level_bids(a.bids, scope_file=a.scope, package=a.package))
        _summary_bids(r)
        _write(r, a.out)
    elif a.cmd == "check-submittal":
        from .specialists.compliance import check_submittal

        r = asyncio.run(check_submittal(a.spec, a.submittal, package=a.package))
        _write(r, a.out)
    elif a.cmd == "delivery-risk":
        from .specialists.delivery_risk import assess_delivery_risk

        r = asyncio.run(assess_delivery_risk(a.schedule, a.pos, a.updates, as_of=a.as_of))
        _write(r, a.out)
    elif a.cmd == "demo":
        from .specialists.bid_leveling import level_bids

        bids_dir = SAMPLES / "switchgear_bids"
        bids = sorted(p for p in bids_dir.iterdir() if p.name.startswith("Bid_"))
        rfq = next(p for p in bids_dir.iterdir() if p.name.startswith("RFQ"))
        r = asyncio.run(level_bids(bids, scope_file=rfq))
        _summary_bids(r)
        _write(r, str(ROOT / "runs" / "demo_bid_leveling.json"))

        from .specialists.compliance import check_submittal
        from .specialists.delivery_risk import assess_delivery_risk

        sc = SAMPLES / "spec_compliance"
        c = asyncio.run(check_submittal(sc / "Spec_26_23_00_LV_Switchgear.pdf", [sc / "Submittal_E_Summit_Ridge_SYN-SRX.pdf"]))
        print(f"\nSubmittal {c.product}: {c.review_action} {c.counts}", file=sys.stderr)
        _write(c, str(ROOT / "runs" / "demo_submittal_review.json"))

        dr = SAMPLES / "delivery_risk"
        d = asyncio.run(assess_delivery_risk(dr / "Project_Alpha_Schedule_Export.csv", dr / "Project_Alpha_Open_POs.xlsx",
                                             sorted((dr / "vendor_updates").glob("*.txt")), as_of="2027-06-15"))
        print(f"\nDelivery risk as of {d.as_of}: baseline {d.baseline_finish}, projected p50 {d.projected_finish_p50}, "
              f"p90 {d.projected_finish_p90}", file=sys.stderr)
        for it in d.items[:3]:
            print(f"  {it.risk_level:<8} {it.po_ref or it.item_id}: {it.description[:50]} (delay p50 {it.project_delay_days_p50} d)", file=sys.stderr)
        _write(d, str(ROOT / "runs" / "demo_delivery_risk.json"))

        from .specialists.package_check import check_package

        alt = asyncio.run(check_submittal(sc / "Spec_26_23_00_LV_Switchgear.pdf", [sc / "Submittal_A_Northgate_SYN-NG4000.pdf"]))
        p = check_package(r, [c, alt], d)
        print(f"\nAward stress test: {r.stress_test.verdict}", file=sys.stderr)
        print(f"\nPackage check: {p.verdict}", file=sys.stderr)
        for f in p.findings:
            print(f"  {f.severity:<8} {f.title}", file=sys.stderr)
        _write(p, str(ROOT / "runs" / "demo_package_check.json"))


if __name__ == "__main__":
    main()

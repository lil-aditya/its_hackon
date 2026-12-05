"""MCP server exposing the Plumbline specialists to Amber (or any MCP client).

  stdio (default):        uv run plumbline-mcp
  streamable HTTP:        uv run plumbline-mcp --http --port 8765

Every tool takes file paths (or inline base64 documents), returns structured JSON in the
shared Plumbline formats, and includes citations, confidence scores and a human-review flag.
"""

from __future__ import annotations

import argparse
import base64
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from mcp.server.mcpserver import MCPServer

from .documents import load_document
from .schemas import BidLevelingReport, ComplianceReport, DeliveryRiskReport, PackageCheckReport

INSTRUCTIONS = """Plumbline: procurement specialists for construction. Each tool reads the documents you pass,
returns structured JSON where every fact carries a citation (file + page/row + verbatim quote, verified by code),
a confidence score, and a human_review flag with reasons. When human_review.required is true, do not act on the
result without a person's sign-off. Files can be passed as paths readable by this server or inline as base64."""

mcp = MCPServer(name="plumbline", title="Plumbline procurement specialists", instructions=INSTRUCTIONS, version="0.1.0")


class InlineDocument(BaseModel):
    name: str = Field(description="File name including extension, e.g. 'bid_a.pdf'")
    content_base64: str


FileRef = str | InlineDocument


def _src(ref: FileRef | dict) -> Any:
    if isinstance(ref, dict):
        ref = InlineDocument(**ref)
    if isinstance(ref, InlineDocument):
        return (ref.name, base64.b64decode(ref.content_base64))
    p = Path(ref).expanduser()
    if not p.is_file():
        raise ValueError(f"File not found: {ref}")
    return p


@mcp.tool(
    title="Level bids",
    description=(
        "Compare vendor bids for one procurement package on a common scope. Catches exclusions and buried conditions "
        "(escalation, freight, validity, deposits), checks arithmetic, prices scope gaps from the other bids, tests lead "
        "times against the required on-site date, and recommends an award with conditions. Pass the RFQ/scope document "
        "as scope_file when you have it; otherwise a common scope is derived from the bids."
    ),
    structured_output=True,
)
async def level_bids(bid_files: list[FileRef], scope_file: FileRef | None = None, package: str | None = None) -> BidLevelingReport:
    from .specialists.bid_leveling import level_bids as run

    return await run([_src(f) for f in bid_files], scope_file=_src(scope_file) if scope_file else None, package=package)


@mcp.tool(
    title="Check submittal against spec",
    description=(
        "Review a product-data submittal against a specification section, requirement by requirement: complies, "
        "deviates, missing or needs review, citing both documents. Numeric ratings are checked by code with unit "
        "conversion. Returns a submittal review action (no exceptions taken / make corrections noted / revise and "
        "resubmit) and draft reviewer comments."
    ),
    structured_output=True,
)
async def check_submittal(spec_file: FileRef, submittal_files: list[FileRef], package: str | None = None) -> ComplianceReport:
    from .specialists.compliance import check_submittal as run

    return await run(_src(spec_file), [_src(f) for f in submittal_files], package=package)


@mcp.tool(
    title="Assess delivery risk",
    description=(
        "Find the equipment deliveries that will really delay the project. Links each PO line to the schedule activity "
        "that needs it, reads vendor updates for slips and test failures, re-runs the critical path with each delivery "
        "as a constraint, and ranks items by days of project delay at p50 and p90, with recommended actions. "
        "schedule_file: CSV/XLSX schedule export with predecessors. po_file: CSV/XLSX open PO log. "
        "update_files: vendor emails/letters (txt, pdf, docx)."
    ),
    structured_output=True,
)
async def assess_delivery_risk(
    schedule_file: FileRef,
    po_file: FileRef,
    update_files: list[FileRef] | None = None,
    as_of: str | None = None,
    project: str | None = None,
) -> DeliveryRiskReport:
    from .specialists.delivery_risk import assess_delivery_risk as run

    return await run(_src(schedule_file), _src(po_file), [_src(f) for f in (update_files or [])], as_of=as_of, project=project)


@mcp.tool(
    title="Cross-check a package",
    description=(
        "Read the three specialists' reports together for one package and find what none of them sees alone: bid lines "
        "priced as included whose product data deviates from the spec (hidden gaps), open bid conditions the submittal "
        "confirms, spec deviations the bid never mentioned, and a resubmittal that will eat the PO's schedule float. Also "
        "stress-tests the award against the gap prices leveling had to estimate. Pure code, no model calls: pass the JSON "
        "returned by level_bids, check_submittal (one or more, e.g. the recommended vendor and a runner-up) and "
        "assess_delivery_risk."
    ),
    structured_output=True,
)
def check_package(
    bid_report: dict,
    submittal_reports: list[dict] | None = None,
    delivery_report: dict | None = None,
) -> PackageCheckReport:
    from .specialists.package_check import check_package as run

    return run(
        BidLevelingReport.model_validate(bid_report),
        [ComplianceReport.model_validate(s) for s in (submittal_reports or [])],
        DeliveryRiskReport.model_validate(delivery_report) if delivery_report else None,
    )


class SourceText(BaseModel):
    file: str
    locator: str
    text: str


@mcp.tool(
    title="Read a cited source",
    description="Return the full text at a citation's locator (e.g. 'p3', 'Bids!R12', 'para5'), so a citation can be checked or shown to a person.",
    structured_output=True,
    annotations=None,
)
def read_source(file: FileRef, locator: str) -> SourceText:
    doc = load_document(_src(file))
    chunk = doc.chunk(locator)
    if chunk is None:
        raise ValueError(f"No locator {locator!r} in {doc.file}. Available: {', '.join(c.loc for c in doc.chunks[:40])}")
    return SourceText(file=doc.file, locator=chunk.loc, text=chunk.text)


def main() -> None:
    ap = argparse.ArgumentParser(prog="plumbline-mcp")
    ap.add_argument("--http", action="store_true", help="Serve over streamable HTTP instead of stdio")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    if a.http:
        mcp.run(transport="streamable-http", host=a.host, port=a.port)
    else:
        mcp.run()


if __name__ == "__main__":
    main()

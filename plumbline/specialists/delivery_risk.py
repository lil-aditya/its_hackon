"""Schedule and delivery risk specialist.

Finds the equipment that will really hold up the project. It links each purchase-order line to
the schedule activity that needs it, reads vendor updates for slips, then re-runs the critical
path with each delivery as a constraint, so the risk is measured in days of project delay, not
in how late the PO looks. Gives p50/p90 delivery dates instead of a single guess.

The model is used for three narrow jobs: working out which spreadsheet column is which, reading
vendor emails into dated signals, and linking PO lines that have no equipment tag. Dates, float
and delay are computed by code.
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, Field

from ..documents import Document, load_documents
from ..llm import GROUNDING_RULES, Gemini, Tracker
from ..schemas import Citation, DeliveryRiskItem, DeliveryRiskReport, HumanReview, RiskSignal
from .common import Ev, ocr_scanned_pages, parse_date, to_citation

SPECIALIST = "delivery_risk"

# p90 buffer on top of the p50 date, by the strongest signal on the line (days).
# A transparent heuristic: test failures and allocation cuts tend to slip again.
P90_BUFFER_DAYS = {
    "test_failure": 28, "slip": 21, "partial_shipment": 14, "no_date": 14, "other": 14,
    "none": 10, "on_track": 7, "delivered": 0, "price_change": 10,
}
STALE_AFTER_DAYS = 14


# --------------------------------------------------------------------------- model schemas


class XScheduleCols(BaseModel):
    activity_id: str | None
    name: str | None
    duration: str | None
    start: str | None
    finish: str | None
    predecessors: str | None
    tags: str | None
    total_float: str | None


class XPOCols(BaseModel):
    po_number: str | None
    line: str | None
    description: str | None
    vendor: str | None
    tags: str | None
    promised_date: str | None
    status: str | None
    last_confirmation: str | None


class XColumnMaps(BaseModel):
    schedule: XScheduleCols = Field(description="Exact header names from the schedule file, or null")
    pos: XPOCols = Field(description="Exact header names from the PO file, or null")
    duration_unit: Literal["calendar_days", "working_days", "hours", "weeks", "unknown"]


class XSignal(BaseModel):
    po_number: str | None
    tags: list[str] = Field(description="Equipment tags the update is about, as written")
    item_text: str
    kind: Literal["slip", "test_failure", "partial_shipment", "on_track", "delivered", "price_change", "no_date", "other"]
    new_delivery_date: str | None = Field(description="Delivery TO SITE date, YYYY-MM-DD, if stated (not the ship date unless that is all there is)")
    summary: str
    evidence: Ev


class XSignals(BaseModel):
    signals: list[XSignal]


class XLink(BaseModel):
    po_key: str
    activity_id: str | None = Field(description="The first schedule activity that needs this material on site, or null if none fits")
    confidence: float
    reasoning: str


class XLinks(BaseModel):
    links: list[XLink]


SYSTEM = "You are a construction project controls engineer. You are precise about dates and never guess.\n" + GROUNDING_RULES

COLS_PROMPT = """Identify which column in each file holds each field. Return the exact header names as they appear after "HEADER:".

SCHEDULE FILE (first rows):
{sched}

PURCHASE ORDER FILE (first rows):
{pos}
"""

SIGNAL_PROMPT = """Open purchase-order lines:
{pos}

Read this vendor update and extract every delivery-relevant signal: slips, test failures, partial shipments, on-track
confirmations, deliveries. Link each to a PO number and equipment tags when the update names them. Use the delivery-to-site
date when stated. If an update covers several units with different dates, return one signal per group of units.

{doc}
"""

LINK_PROMPT = """These purchase-order lines have no equipment tag that matches the schedule. For each, choose the FIRST
schedule activity that needs that material on site (usually the 'set' or 'install' activity for it). If nothing fits, return null.

PO lines:
{pos}

Schedule activities:
{acts}
"""


# --------------------------------------------------------------------------- data


@dataclass
class Activity:
    aid: str
    name: str
    duration: int
    preds: list[tuple[str, str, int]]  # (pred id, relation, lag days)
    tags: set[str]
    start: date | None
    citation: Citation | None


@dataclass
class POLine:
    key: str
    po: str
    line: str
    description: str
    vendor: str | None
    tags: set[str]
    promised: date | None
    status: str | None
    last_confirmation: date | None
    citation: Citation | None
    signals: list[RiskSignal] = field(default_factory=list)
    signal_kinds: list[str] = field(default_factory=list)


def _tags(s: str | None) -> set[str]:
    if not s:
        return set()
    return {t.strip().upper() for t in re.split(r"[;,/\n]+", s) if t.strip()}


def _num(s: str | None) -> float | None:
    if s is None:
        return None
    m = re.search(r"-?\d+(?:\.\d+)?", s.replace(",", ""))
    return float(m.group(0)) if m else None


_PRED_RE = re.compile(r"([A-Za-z0-9][A-Za-z0-9_.\-]*?)(?:\s*:?\s*(FS|SS|FF|SF))?(?:\s*([+-]\s*\d+)\s*d?)?$", re.IGNORECASE)


def _preds(s: str | None) -> list[tuple[str, str, int]]:
    out = []
    for part in re.split(r"[;,]+", s or ""):
        part = part.strip()
        if not part:
            continue
        m = _PRED_RE.match(part)
        if m:
            out.append((m.group(1), (m.group(2) or "FS").upper(), int((m.group(3) or "0").replace(" ", ""))))
    return out


# --------------------------------------------------------------------------- CPM


class Network:
    def __init__(self, acts: dict[str, Activity], project_start: date):
        self.acts = acts
        self.start = project_start
        self.order = self._topo()

    def _topo(self) -> list[str]:
        indeg = {a: 0 for a in self.acts}
        succ: dict[str, list[str]] = {a: [] for a in self.acts}
        for a in self.acts.values():
            for p, _, _ in a.preds:
                if p in self.acts:
                    indeg[a.aid] += 1
                    succ[p].append(a.aid)
        ready = [a for a, d in indeg.items() if d == 0]
        out = []
        while ready:
            n = ready.pop(0)
            out.append(n)
            for s in succ[n]:
                indeg[s] -= 1
                if indeg[s] == 0:
                    ready.append(s)
        if len(out) != len(self.acts):  # a loop in the logic: fall back to file order
            out += [a for a in self.acts if a not in out]
        self.succ = succ
        return out

    def forward(self, not_before: dict[str, date] | None = None) -> tuple[dict[str, date], dict[str, date]]:
        es: dict[str, date] = {}
        ef: dict[str, date] = {}
        nb = not_before or {}
        for aid in self.order:
            a = self.acts[aid]
            start = self.start
            for p, rel, lag in a.preds:
                if p not in es:
                    continue
                if rel == "SS":
                    start = max(start, es[p] + timedelta(days=lag))
                elif rel == "FF":
                    start = max(start, ef[p] + timedelta(days=lag - a.duration))
                elif rel == "SF":
                    start = max(start, es[p] + timedelta(days=lag - a.duration))
                else:
                    start = max(start, ef[p] + timedelta(days=lag))
            if aid in nb:
                start = max(start, nb[aid])
            es[aid] = start
            ef[aid] = start + timedelta(days=a.duration)
        return es, ef

    def finish(self, not_before: dict[str, date] | None = None) -> date:
        _, ef = self.forward(not_before)
        return max(ef.values())

    def late_starts(self) -> dict[str, date]:
        es, ef = self.forward()
        end = max(ef.values())
        lf: dict[str, date] = {}
        ls: dict[str, date] = {}
        for aid in reversed(self.order):
            a = self.acts[aid]
            finish = end
            for s in self.succ.get(aid, []):
                sa = self.acts[s]
                for p, rel, lag in sa.preds:
                    if p != aid:
                        continue
                    if rel == "SS":
                        finish = min(finish, ls[s] - timedelta(days=lag) + timedelta(days=a.duration))
                    elif rel == "FF":
                        finish = min(finish, lf[s] - timedelta(days=lag))
                    else:
                        finish = min(finish, ls[s] - timedelta(days=lag))
            lf[aid] = finish
            ls[aid] = finish - timedelta(days=a.duration)
        return ls


# --------------------------------------------------------------------------- entry point


async def assess_delivery_risk(
    schedule_file,
    po_file,
    update_files: list | None = None,
    as_of: str | date | None = None,
    project: str | None = None,
    llm: Gemini | None = None,
    tracker: Tracker | None = None,
) -> DeliveryRiskReport:
    llm = llm or Gemini()
    tracker = tracker or Tracker(SPECIALIST)
    update_files = list(update_files or [])
    docs = load_documents([schedule_file, po_file] + update_files)
    sched_doc, po_doc, upd_docs = docs[0], docs[1], docs[2:]
    tracker.log(f"Loaded schedule {sched_doc.file}, POs {po_doc.file} and {len(upd_docs)} vendor update(s)")
    await ocr_scanned_pages(upd_docs, llm, tracker)

    # 1. which column is which
    maps = await llm.structured(tracker, purpose="Map spreadsheet columns", system=SYSTEM, schema=XColumnMaps,
                                prompt=COLS_PROMPT.format(sched=_head(sched_doc), pos=_head(po_doc)))
    acts, warnings = _parse_schedule(sched_doc, maps)
    pos = _parse_pos(po_doc, maps)
    if maps.duration_unit == "working_days":
        warnings.append("Durations are in working days; treated as calendar days, so dates are approximate")
    tracker.log(f"Parsed {len(acts)} activities and {len(pos)} PO line(s)")
    if not acts or not pos:
        raise ValueError("Could not read activities or PO lines from the files; check the column headers")

    project_start = min((a.start for a in acts.values() if a.start), default=None) or date.today()
    net = Network(acts, project_start)
    has_logic = any(a.preds for a in acts.values())
    if not has_logic:
        warnings.append("The schedule has no predecessor logic; float and project delay cannot be computed")
    base_es, base_ef = net.forward()
    baseline_finish = max(base_ef.values())
    ls = net.late_starts()
    tracker.log(f"Critical path computed: baseline finish {baseline_finish.isoformat()}")

    as_of_d = parse_date(str(as_of)) if as_of else None
    if as_of_d is None:
        dates = [parse_date(d.file) for d in upd_docs]
        as_of_d = max([d for d in dates if d] or [date.today()])

    # 2. vendor updates -> signals
    po_list = "\n".join(f"- {p.po} line {p.line}: {p.description} | vendor {p.vendor} | tags {', '.join(sorted(p.tags)) or 'none'}" for p in pos.values())
    sig_results = await asyncio.gather(*(
        llm.structured(tracker, purpose=f"Read vendor update {d.file}", system=SYSTEM, schema=XSignals,
                       prompt=SIGNAL_PROMPT.format(pos=po_list, doc=d.to_prompt()))
        for d in upd_docs
    ))
    unmatched_signals = 0
    for d, res in zip(upd_docs, sig_results):
        for s in res.signals:
            line = _match_signal(s, pos)
            if line is None:
                unmatched_signals += 1
                continue
            cit = to_citation(d, s.evidence)
            nd = parse_date(s.new_delivery_date)
            line.signals.append(RiskSignal(kind=s.kind, text=s.summary, new_date=nd,
                                           slip_days=(nd - line.promised).days if (nd and line.promised) else None, citation=cit))
            line.signal_kinds.append(s.kind)
    if unmatched_signals:
        warnings.append(f"{unmatched_signals} vendor signal(s) could not be matched to a PO line")

    # 3. link PO lines to activities
    links: dict[str, tuple[list[str], str, float]] = {}
    untagged = []
    for p in pos.values():
        hits = [a for a in acts.values() if p.tags and (p.tags & a.tags)]
        if hits:
            first = min(hits, key=lambda a: (base_es[a.aid], a.aid))
            links[p.key] = ([first.aid] + [a.aid for a in hits if a.aid != first.aid], "tag_match", 0.97)
        else:
            untagged.append(p)
    if untagged:
        act_list = "\n".join(f"- {a.aid}: {a.name}" for a in acts.values())
        pl = "\n".join(f"- {p.key}: {p.description} (vendor {p.vendor})" for p in untagged)
        res = await llm.structured(tracker, purpose="Link untagged PO lines to activities", system=SYSTEM, schema=XLinks,
                                   prompt=LINK_PROMPT.format(pos=pl, acts=act_list))
        for lk in res.links:
            if lk.po_key in pos and lk.activity_id in acts:
                links[lk.po_key] = ([lk.activity_id], "model_match", round(max(0.0, min(1.0, lk.confidence)) * 0.9, 2))

    # 4. score every line
    items: list[DeliveryRiskItem] = []
    p50_constraints: dict[str, date] = {}
    p90_constraints: dict[str, date] = {}
    unlinked: list[str] = []
    for p in pos.values():
        linked, method, link_conf = links.get(p.key, ([], "none", 0.0))
        dated = [s.new_date for s in p.signals if s.new_date]
        p50 = max(dated) if dated else p.promised
        kinds = p.signal_kinds or ["none"]
        strongest = max(kinds, key=lambda k: P90_BUFFER_DAYS.get(k, 14))
        if strongest == "delivered" or (dated and all(k == "delivered" for k in kinds)):
            buffer = 0
        else:
            buffer = P90_BUFFER_DAYS.get(strongest, 14)
        signals = list(p.signals)
        last = max([d for d in [p.last_confirmation] if d] + [parse_date(s.citation.file) for s in p.signals if s.citation and parse_date(s.citation.file)], default=None)
        if not p.signals and last and (as_of_d - last).days > STALE_AFTER_DAYS:
            buffer += 7
            signals.append(RiskSignal(kind="stale_confirmation", text=f"No vendor update since {last.isoformat()} ({(as_of_d - last).days} days before {as_of_d.isoformat()})", citation=p.citation))
        p90 = p50 + timedelta(days=buffer) if p50 else None

        need = linked[0] if linked else None
        if need is None:
            unlinked.append(p.key)
        ros = base_es[need] if need else None
        float_days = (ls[need] - p50).days if (need and p50 and has_logic) else ((ros - p50).days if (ros and p50) else None)
        delay50 = delay90 = 0
        if need and p50 and has_logic:
            delay50 = max(0, (net.finish({need: p50}) - baseline_finish).days)
            p50_constraints[need] = max(p50, p50_constraints.get(need, p50))
            if p90:
                delay90 = max(0, (net.finish({need: p90}) - baseline_finish).days)
                p90_constraints[need] = max(p90, p90_constraints.get(need, p90))
        crit = bool(need and has_logic and (ls[need] - base_es[need]).days <= 0)

        if need is None or p50 is None:
            level = "unknown"
        elif delay50 > 0:
            level = "critical"
        elif delay90 > 0 or (float_days is not None and float_days < 7):
            level = "high"
        elif float_days is not None and float_days < 28:
            level = "medium"
        else:
            level = "low"

        sig_conf = 1.0 if all((s.citation is None or s.citation.verified) for s in p.signals) else 0.6
        conf = round((link_conf if need else 0.3) * sig_conf * (1.0 if p50 else 0.5), 2)
        items.append(DeliveryRiskItem(
            item_id=p.key, description=p.description, vendor=p.vendor, po_ref=f"{p.po} line {p.line}", po_citation=p.citation,
            linked_activities=linked, link_method=method, link_confidence=link_conf if need else 0.0,
            required_on_site=ros, promised_delivery=p.promised, expected_delivery_p50=p50, expected_delivery_p90=p90,
            float_days=float_days, on_critical_path=crit, project_delay_days_p50=delay50, project_delay_days_p90=delay90,
            risk_level=level, signals=signals,
            recommended_actions=_actions(p, level, strongest, need, acts, float_days, delay50, delay90, p50, ros),
            confidence=conf,
        ))

    order = {"critical": 0, "high": 1, "unknown": 2, "medium": 3, "low": 4}
    items.sort(key=lambda i: (order[i.risk_level], -i.project_delay_days_p90, i.float_days if i.float_days is not None else 9999))

    fin50 = net.finish(p50_constraints) if has_logic else None
    fin90 = net.finish(p90_constraints) if has_logic else None
    reasons = []
    crit_items = [i for i in items if i.risk_level == "critical"]
    if crit_items:
        reasons.append(f"{len(crit_items)} item(s) delay substantial completion at p50: " + ", ".join(f"{i.po_ref} (+{i.project_delay_days_p50} d)" for i in crit_items))
    if unlinked:
        reasons.append(f"{len(unlinked)} PO line(s) could not be linked to the schedule: " + ", ".join(unlinked))
    weak = [i.item_id for i in items if i.link_method == "model_match" and i.link_confidence < 0.7]
    if weak:
        reasons.append("Low-confidence schedule links: " + ", ".join(weak))
    reasons += warnings
    tracker.log(f"Projected finish p50 {fin50}, p90 {fin90} (baseline {baseline_finish})")

    return DeliveryRiskReport(
        project=project or "Project",
        as_of=as_of_d,
        baseline_finish=baseline_finish,
        projected_finish_p50=fin50,
        projected_finish_p90=fin90,
        items=items,
        unlinked_po_lines=unlinked,
        human_review=HumanReview(required=bool(reasons), reasons=reasons),
        run=tracker.run_info([d.info() for d in docs]),
    )


# --------------------------------------------------------------------------- helpers


def _head(doc: Document, n: int = 6) -> str:
    rows = doc.chunks[: n + 4]
    return "\n".join(f"[[{c.loc}]] {c.text}" for c in rows)


def _get(c, col: str | None) -> str | None:
    if not col or not c.cells:
        return None
    if col in c.cells:
        return c.cells[col]
    low = col.strip().lower()
    for k, v in c.cells.items():
        if k.strip().lower() == low:
            return v
    return None


def _parse_schedule(doc: Document, maps: XColumnMaps) -> tuple[dict[str, Activity], list[str]]:
    m = maps.schedule
    acts: dict[str, Activity] = {}
    warnings = []
    for c in doc.chunks:
        aid = _get(c, m.activity_id)
        if not aid or c.text.startswith("HEADER:"):
            continue
        dur = _num(_get(c, m.duration))
        start = parse_date(_get(c, m.start))
        finish = parse_date(_get(c, m.finish))
        if dur is None and start and finish:
            dur = (finish - start).days
        if maps.duration_unit == "hours" and dur is not None:
            dur = dur / 8
        if maps.duration_unit == "weeks" and dur is not None:
            dur = dur * 7
        acts[aid.strip()] = Activity(
            aid=aid.strip(), name=_get(c, m.name) or aid, duration=int(round(dur or 0)), preds=_preds(_get(c, m.predecessors)),
            tags=_tags(_get(c, m.tags)), start=start,
            citation=Citation(doc_id=doc.doc_id, file=doc.file, locator=c.loc, row=c.row, sheet=c.sheet, quote=c.text[:160], verified=True, match_score=100),
        )
    missing = {p for a in acts.values() for p, _, _ in a.preds if p not in acts}
    if missing:
        warnings.append(f"Predecessors not found in the schedule: {', '.join(sorted(missing))}")
    return acts, warnings


def _parse_pos(doc: Document, maps: XColumnMaps) -> dict[str, POLine]:
    m = maps.pos
    out: dict[str, POLine] = {}
    for c in doc.chunks:
        po = _get(c, m.po_number)
        if not po or c.text.startswith("HEADER:"):
            continue
        line = _get(c, m.line) or "1"
        key = f"{po.strip()}/{line.strip()}"
        out[key] = POLine(
            key=key, po=po.strip(), line=line.strip(), description=_get(c, m.description) or "", vendor=_get(c, m.vendor),
            tags=_tags(_get(c, m.tags)), promised=parse_date(_get(c, m.promised_date)), status=_get(c, m.status),
            last_confirmation=parse_date(_get(c, m.last_confirmation)),
            citation=Citation(doc_id=doc.doc_id, file=doc.file, locator=c.loc, row=c.row, sheet=c.sheet, quote=c.text[:200], verified=True, match_score=100),
        )
    return out


def _match_signal(s: XSignal, pos: dict[str, POLine]) -> POLine | None:
    tags = {t.strip().upper() for t in s.tags}
    if s.po_number:
        cands = [p for p in pos.values() if p.po.upper() == s.po_number.strip().upper()]
        if len(cands) == 1:
            return cands[0]
        if cands and tags:
            for p in cands:
                if p.tags & tags:
                    return p
        if cands:
            return cands[0]
    if tags:
        for p in pos.values():
            if p.tags & tags:
                return p
    return None


def _actions(p: POLine, level: str, kind: str, need: str | None, acts: dict[str, Activity], float_days, d50, d90, p50, ros) -> list[str]:
    out: list[str] = []
    act = acts[need].name if need else None
    if need is None:
        return [f"Link {p.po} ({p.description}) to the schedule activity that needs it, so its risk can be measured"]
    if level == "critical":
        out.append(f"Escalate {p.po} with {p.vendor}: ask for a recovery schedule and written confirmation of the {p50.isoformat()} date")
        out.append(f"Notify the owner of a potential {d50}-day impact to substantial completion (up to {d90} days at p90)")
        out.append(f"Check whether '{act}' can start with a partial delivery, or whether downstream work can be resequenced")
        out.append("Price expediting options (premium freight, overtime at the factory, alternate component source)")
    elif level == "high":
        out.append(f"Get weekly status from {p.vendor} until {p.po} ships; only {float_days} day(s) of float remain before '{act}' is late" if float_days is not None else f"Get weekly status from {p.vendor}")
        if d90:
            out.append(f"If the p90 date holds, completion moves {d90} days: agree a recovery plan now")
    elif level == "medium":
        out.append(f"Monitor {p.po}: {float_days} days of float remain before '{act}'")
    if kind == "test_failure":
        out.append("Request the test failure report, root cause and retest date; consider witnessing the retest")
    if kind == "partial_shipment":
        out.append(f"Confirm whether '{act}' can proceed with the units that arrive first")
    if kind == "none" and level in ("low", "medium"):
        out.append(f"Ask {p.vendor} to reconfirm the {p.promised.isoformat() if p.promised else 'promised'} delivery date in writing")
    return out

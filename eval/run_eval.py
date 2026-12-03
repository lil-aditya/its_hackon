"""Score every specialist against the hand-written answer keys in eval/ground_truth.json.

  uv run python eval/run_eval.py                 # all specialists
  uv run python eval/run_eval.py bid_leveling    # one specialist

Writes eval/RESULTS.md (scorecard) and eval/results.json (details). Model answers are cached, so a
re-run costs nothing unless prompts or inputs change.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from plumbline.specialists.bid_leveling import level_bids  # noqa: E402
from plumbline.specialists.compliance import check_submittal  # noqa: E402
from plumbline.specialists.delivery_risk import assess_delivery_risk  # noqa: E402

GT = json.loads((ROOT / "eval" / "ground_truth.json").read_text(encoding="utf-8"))
P = lambda rel: ROOT / rel  # noqa: E731


class Score:
    def __init__(self, name: str):
        self.name = name
        self.rows: list[tuple[str, int, int]] = []
        self.misses: list[str] = []
        self.meta: dict = {}

    def add(self, metric: str, ok: int, total: int, misses: list[str] | None = None):
        self.rows.append((metric, ok, total))
        self.misses += misses or []


def _text(f) -> str:
    return " ".join([f.title, f.detail, f.category] + [c.quote for c in f.citations]).lower()


def score_bids(case: dict, r) -> Score:
    s = Score(case["name"])
    by = {}
    for e in case["expected"]:
        hit = [b for b in r.bids if e["match"].lower() in b.vendor.lower() or e["match"].lower() in b.file.lower()]
        by[e["match"]] = hit[0] if hit else None
    ok = sum(1 for e in case["expected"] if by[e["match"]] and by[e["match"]].base_bid == e["base_bid"])
    s.add("Base bid exact", ok, len(case["expected"]),
          [f"{e['match']}: base {by[e['match']].base_bid if by[e['match']] else 'missing'} != {e['base_bid']}" for e in case["expected"]
           if not (by[e["match"]] and by[e["match"]].base_bid == e["base_bid"])])
    lv = [e for e in case["expected"] if "leveled_total" in e]
    if lv:
        good = [e for e in lv if by[e["match"]] and by[e["match"]].leveled_total == e["leveled_total"]]
        s.add("Leveled total exact", len(good), len(lv),
              [f"{e['match']}: leveled {by[e['match']].leveled_total if by[e['match']] else None} != {e['leveled_total']}" for e in lv if e not in good])

    # gaps (exclusions / conditions) found
    g_ok, g_tot, g_miss = 0, 0, []
    for e in case["expected"]:
        b = by[e["match"]]
        for g in e["gaps"]:
            g_tot += 1
            found = False
            if b:
                if "scope_id" in g:
                    cv = next((c for c in b.coverage if c.scope_id == g["scope_id"]), None)
                    found = bool(cv and cv.status.value in g["status"])
                else:
                    scope_desc = {sc.scope_id: sc.description.lower() for sc in r.scope}
                    found = any(cv.status.value in g["status"] and any(k in scope_desc.get(cv.scope_id, "") for k in g["keywords"]) for cv in b.coverage)
                    found = found or any(any(k in (x.text or "").lower() for k in g["keywords"]) for x in b.exclusions)
            g_ok += found
            if not found:
                g_miss.append(f"{e['match']}: gap {g.get('scope_id') or g.get('keywords')} not found as {g['status']}")
    s.add("Scope gaps and conditions found", g_ok, g_tot, g_miss)

    # full coverage matrix accuracy (RFQ cases only)
    if case.get("default_status"):
        cells = ok_cells = 0
        miss = []
        for e in case["expected"]:
            b = by[e["match"]]
            special = {g["scope_id"]: g["status"] for g in e["gaps"] if "scope_id" in g}
            for sc in r.scope:
                cells += 1
                want = special.get(sc.scope_id, case["default_status"])
                cv = next((c for c in b.coverage if c.scope_id == sc.scope_id), None) if b else None
                if cv and cv.status.value in want:
                    ok_cells += 1
                else:
                    miss.append(f"{e['match']} {sc.scope_id}: {cv.status.value if cv else None} (want {want})")
        s.add("Coverage matrix cells correct", ok_cells, cells, miss)

    # risk flags
    f_ok, f_tot, f_miss = 0, 0, []
    for e in case["expected"]:
        b = by[e["match"]]
        for fl in e["flags"]:
            f_tot += 1
            hit = False
            for f in (b.findings if b else []):
                cat_ok = "category" in fl and f.category in fl["category"]
                kw_ok = "keywords" in fl and any(k in _text(f) for k in fl["keywords"])
                sev_ok = "severity" not in fl or f.severity in fl["severity"]
                if (cat_ok or kw_ok) and sev_ok:
                    hit = True
                    break
            f_ok += hit
            if not hit:
                f_miss.append(f"{e['match']}: flag '{fl['name']}' not raised")
    s.add("Risk flags raised", f_ok, f_tot, f_miss)

    fp = [(e["match"], f.title) for e in case["expected"] if e.get("no_critical") and by[e["match"]]
          for f in by[e["match"]].findings if f.severity == "critical"]
    n_nc = sum(1 for e in case["expected"] if e.get("no_critical"))
    s.add("Bids with no false critical alarm", n_nc - len({m for m, _ in fp}), n_nc, [f"{m}: false critical '{t}'" for m, t in fp])

    rec_ok = bool(r.recommendation.recommended_vendor and case["recommended"].lower() in r.recommendation.recommended_vendor.lower())
    s.add("Recommended the right vendor", int(rec_ok), 1, [] if rec_ok else [f"recommended {r.recommendation.recommended_vendor}"])
    if case.get("human_review") is not None:
        hr_ok = r.recommendation.human_review.required == case["human_review"]
        s.add("Human review flag as expected", int(hr_ok), 1, [] if hr_ok else ["human review flag differs"])
    q = sum(b.verification.quotes_verified for b in r.bids)
    qt = sum(b.verification.quotes_total for b in r.bids)
    n = sum(b.verification.numbers_verified for b in r.bids)
    nt = sum(b.verification.numbers_total for b in r.bids)
    s.add("Citations verified in source", q, qt)
    s.add("Extracted numbers verified in source", n, nt)
    s.meta = {"run": r.run}
    return s


def _match_req(res, keywords):
    hay = f"{res.parameter} {res.requirement} {res.required_value or ''}".lower()
    return all(k in hay for k in keywords)


def score_compliance(case: dict, r) -> Score:
    s = Score(case["name"])
    ok, miss = 0, []
    for e in case["expected"]:
        cands = [x for x in r.results if _match_req(x, e["keywords"])]
        good = any(x.status.value in e["status"] for x in cands)
        ok += good
        if not good:
            miss.append(f"{e['keywords']}: got {[x.status.value for x in cands] or 'no matching requirement'} want {e['status']}")
    s.add("Requirement verdicts correct", ok, len(case["expected"]), miss)
    act = r.review_action in case["review_action"]
    s.add("Review action correct", int(act), 1, [] if act else [f"action {r.review_action}"])
    cits = [c for x in r.results for c in ([x.spec_citation] if x.spec_citation else []) + x.submittal_citations]
    s.add("Citations verified in source", sum(c.verified for c in cits), len(cits))
    s.meta = {"run": r.run}
    return s


def score_delivery(case: dict, r) -> Score:
    s = Score(case["name"])
    by = {i.po_ref.split()[0]: i for i in r.items if i.po_ref}
    lvl = [e for e in case["expected"] if by.get(e["po"]) and by[e["po"]].risk_level == e["risk_level"]]
    s.add("Risk level correct", len(lvl), len(case["expected"]),
          [f"{e['po']}: {by[e['po']].risk_level if e['po'] in by else 'missing'} want {e['risk_level']}" for e in case["expected"] if e not in lvl])
    link = [e for e in case["expected"] if by.get(e["po"]) and by[e["po"]].linked_activities[:1] == [e["activity"]]]
    s.add("Linked to the right activity", len(link), len(case["expected"]),
          [f"{e['po']}: {by[e['po']].linked_activities if e['po'] in by else None} want {e['activity']}" for e in case["expected"] if e not in link])
    dl = [e for e in case["expected"] if "delay_p50" in e]
    dok = [e for e in dl if by.get(e["po"]) and by[e["po"]].project_delay_days_p50 == e["delay_p50"]]
    s.add("Project delay (days) exact", len(dok), len(dl), [f"{e['po']}: delay mismatch" for e in dl if e not in dok])
    fin = str(r.projected_finish_p50) == case["projected_finish_p50"]
    s.add("Projected completion exact", int(fin), 1, [] if fin else [f"projected {r.projected_finish_p50}"])
    sigs = [sg.citation for i in r.items for sg in i.signals if sg.citation and sg.kind != "stale_confirmation"]
    s.add("Vendor-update citations verified", sum(c.verified for c in sigs), len(sigs))
    s.meta = {"run": r.run}
    return s


async def main(which: list[str]):
    scores: list[Score] = []
    if not which or "bid_leveling" in which:
        for case in GT["bid_leveling"]:
            r = await level_bids([P(b) for b in case["bids"]], scope_file=P(case["scope"]) if case["scope"] else None)
            scores.append(score_bids(case, r))
    if not which or "compliance" in which:
        for case in GT["compliance"]:
            r = await check_submittal(P(case["spec"]), [P(x) for x in case["submittals"]])
            scores.append(score_compliance(case, r))
    if not which or "delivery_risk" in which:
        for case in GT["delivery_risk"]:
            r = await assess_delivery_risk(P(case["schedule"]), P(case["pos"]), [P(u) for u in case["updates"]], as_of=case["as_of"])
            scores.append(score_delivery(case, r))

    lines = [f"# Evaluation results\n\nRun {datetime.now().strftime('%Y-%m-%d %H:%M')}. Answer keys: `eval/ground_truth.json`.\n"]
    tot_ok = tot = 0
    for s in scores:
        run = s.meta.get("run")
        lines.append(f"## {s.name}\n")
        if run:
            retries = sum(1 for st in run.steps if " busy " in st or "rate limit" in st or "rate-limited" in st)
            lines.append(f"Model: {', '.join(m.model for m in run.models)} · {run.llm_calls} calls · "
                         f"{run.input_tokens:,} in / {run.output_tokens:,} out tokens · est. ${run.est_cost_usd:.4f} per run · {run.latency_s:.1f} s"
                         f"{' (cached)' if run.cache_hits == run.llm_calls and run.llm_calls else ''}"
                         f"{f' (incl. {retries} free-tier busy/rate-limit retries)' if retries else ''}\n")
        lines.append("| Check | Score |\n|---|---|")
        for metric, ok, total in s.rows:
            lines.append(f"| {metric} | {ok}/{total} ({(ok / total * 100 if total else 100):.0f}%) |")
            if not metric.startswith("Citations") and not metric.startswith("Extracted") and not metric.startswith("Vendor-update"):
                tot_ok += ok
                tot += total
        if s.misses:
            lines.append("\nMisses:\n" + "\n".join(f"- {m}" for m in s.misses))
        lines.append("")
    lines.insert(1, f"**Overall: {tot_ok}/{tot} checks passed ({tot_ok / tot * 100:.0f}%)**\n" if tot else "")
    out = "\n".join(lines)
    (ROOT / "eval" / "RESULTS.md").write_text(out, encoding="utf-8")
    (ROOT / "eval" / "results.json").write_text(json.dumps([{"name": s.name, "rows": s.rows, "misses": s.misses} for s in scores], indent=2), encoding="utf-8")
    print(out)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    import logging

    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    logging.getLogger("plumbline").setLevel(logging.INFO)
    t0 = time.time()
    asyncio.run(main(sys.argv[1:]))
    print(f"\n(eval took {time.time() - t0:.0f}s)")

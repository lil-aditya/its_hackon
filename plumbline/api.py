"""Web API and UI server.

  uv run uvicorn plumbline.api:app --port 8000      then open http://127.0.0.1:8000
"""

from __future__ import annotations

import asyncio
import json
import re
import shutil
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from .config import ROOT, get_settings
from .documents import Document, load_document, render_page_png
from .llm import LLMError, MissingAPIKey, Tracker

WEB = ROOT / "web"
SAMPLES = ROOT / "samples" / "project_alpha"

app = FastAPI(title="Plumbline", version="0.1.0", description="Verified procurement specialist agents")
app.mount("/static", StaticFiles(directory=WEB), name="static")


@dataclass
class Job:
    id: str
    kind: str
    tracker: Tracker
    files: dict[str, Path]
    status: str = "running"
    result: dict | None = None
    error: str | None = None
    created: float = field(default_factory=time.time)
    docs: dict[str, Document] = field(default_factory=dict)


JOBS: dict[str, Job] = {}


SAMPLE_SETS = {
    "bid-leveling": {
        "title": "Project Alpha: 480 V switchgear, 5 bids + RFQ",
        "scope": "switchgear_bids/RFQ-ALPHA-262300_480V_Switchgear.pdf",
        "bids": [
            "switchgear_bids/Bid_A_Northgate_Electrical_Supply.pdf",
            "switchgear_bids/Bid_B_Ridgeline_Switchgear.pdf",
            "switchgear_bids/Bid_C_Castellan_Power_Products.pdf",
            "switchgear_bids/Bid_D_Brightwater_Electric_BidForm.xlsx",
            "switchgear_bids/Bid_E_Summit_Ridge_Power.docx",
        ],
    },
    "compliance": {
        "title": "Project Alpha: spec 26 23 00 vs Summit Ridge submittal",
        "spec": "spec_compliance/Spec_26_23_00_LV_Switchgear.pdf",
        "submittals": ["spec_compliance/Submittal_E_Summit_Ridge_SYN-SRX.pdf"],
        "alternates": {"Northgate submittal": ["spec_compliance/Submittal_A_Northgate_SYN-NG4000.pdf"]},
    },
    "delivery-risk": {
        "title": "Project Alpha: schedule, 7 open POs, 4 vendor updates",
        "schedule": "delivery_risk/Project_Alpha_Schedule_Export.csv",
        "pos": "delivery_risk/Project_Alpha_Open_POs.xlsx",
        "updates": [
            "delivery_risk/vendor_updates/2027-06-09_Ironwood_Gensets_update.txt",
            "delivery_risk/vendor_updates/2027-06-11_Coldbrook_Transformer_update.txt",
            "delivery_risk/vendor_updates/2027-06-12_Polar_Ridge_Chillers_update.txt",
            "delivery_risk/vendor_updates/2027-06-14_Brightline_UPS_update.txt",
        ],
        "as_of": "2027-06-15",
    },
}


# --------------------------------------------------------------------------- pages


@app.get("/")
def index():
    return FileResponse(WEB / "index.html")


@app.get("/api/health")
def health():
    s = get_settings()
    return {"model": s.model, "fallback_model": s.fallback_model, "key_configured": bool(s.api_key),
            "replay_only": s.replay_only, "free_tier": s.free_tier}


@app.get("/api/samples")
def samples():
    def files(spec):
        out = {}
        for k, v in spec.items():
            if isinstance(v, str) and "/" in v:
                out[k] = Path(v).name
            elif isinstance(v, list):
                out[k] = [Path(x).name for x in v]
        return out

    return {k: {"title": v["title"], "files": files(v)} for k, v in SAMPLE_SETS.items()}


# --------------------------------------------------------------------------- jobs


def _new_job(kind: str, specialist: str) -> Job:
    jid = uuid.uuid4().hex[:10]
    job = Job(id=jid, kind=kind, tracker=Tracker(specialist), files={})
    JOBS[jid] = job
    return job


def _job_dir(job: Job) -> Path:
    d = get_settings().runs_dir / job.id
    (d / "files").mkdir(parents=True, exist_ok=True)
    return d


async def _save_upload(job: Job, up: UploadFile) -> Path:
    name = re.sub(r"[^A-Za-z0-9._ -]+", "_", Path(up.filename or "upload").name)
    dest = _job_dir(job) / "files" / name
    with dest.open("wb") as f:
        shutil.copyfileobj(up.file, f)
    job.files[name] = dest
    return dest


def _samples_only(sample: str | None) -> None:
    """In replay mode without a key (the public demo), only the bundled samples have saved answers. Say so up front
    instead of reading an uploaded file and failing at the first model call."""
    s = get_settings()
    if not sample and s.replay_only and not s.api_key:
        raise HTTPException(400, "This demo replays saved answers for the bundled samples only, so uploads are off. "
                                 "Click a 'Load sample' button, or run Plumbline locally with a Gemini API key to read your own documents.")


def _sample_path(job: Job, rel: str) -> Path:
    p = SAMPLES / rel
    job.files[p.name] = p
    return p


def _launch(job: Job, coro) -> None:
    async def run():
        try:
            report = await coro
            job.result = json.loads(report.model_dump_json())
            job.status = "done"
            (_job_dir(job) / "report.json").write_text(report.model_dump_json(indent=2), encoding="utf-8")
        except MissingAPIKey as e:
            job.status, job.error = "error", str(e)
        except (LLMError, ValueError) as e:
            job.status, job.error = "error", str(e)
            job.tracker.log(f"Failed: {e}")
        except Exception as e:  # surface anything else to the UI instead of hanging
            job.status, job.error = "error", f"{type(e).__name__}: {e}"
            job.tracker.log(f"Failed: {type(e).__name__}: {e}")

    asyncio.create_task(run())


@app.post("/api/jobs/bid-leveling")
async def start_bid_leveling(
    bids: list[UploadFile] | None = File(None),
    scope: UploadFile | None = File(None),
    sample: str | None = Form(None),
    package: str | None = Form(None),
):
    from .specialists.bid_leveling import level_bids

    _samples_only(sample)
    job = _new_job("bid-leveling", "bid_leveling")
    if sample:
        s = SAMPLE_SETS["bid-leveling"]
        bid_paths = [_sample_path(job, b) for b in s["bids"]]
        scope_path = _sample_path(job, s["scope"])
    else:
        if not bids:
            raise HTTPException(400, "Upload at least one bid")
        bid_paths = [await _save_upload(job, b) for b in bids]
        scope_path = await _save_upload(job, scope) if scope and scope.filename else None
    _launch(job, level_bids(bid_paths, scope_file=scope_path, package=package or None, tracker=job.tracker))
    return {"job_id": job.id}


@app.post("/api/jobs/compliance")
async def start_compliance(
    spec: UploadFile | None = File(None),
    submittals: list[UploadFile] | None = File(None),
    sample: str | None = Form(None),
):
    from .specialists.compliance import check_submittal

    _samples_only(sample)
    job = _new_job("compliance", "spec_compliance")
    if sample:
        s = SAMPLE_SETS["compliance"]
        spec_path = _sample_path(job, s["spec"])
        subs = s["alternates"].get(sample) or s["submittals"]
        sub_paths = [_sample_path(job, x) for x in subs]
    else:
        if not spec or not submittals:
            raise HTTPException(400, "Upload a spec section and at least one submittal document")
        spec_path = await _save_upload(job, spec)
        sub_paths = [await _save_upload(job, x) for x in submittals]
    _launch(job, check_submittal(spec_path, sub_paths, tracker=job.tracker))
    return {"job_id": job.id}


@app.post("/api/jobs/delivery-risk")
async def start_delivery_risk(
    schedule: UploadFile | None = File(None),
    pos: UploadFile | None = File(None),
    updates: list[UploadFile] | None = File(None),
    as_of: str | None = Form(None),
    project: str | None = Form(None),
    sample: str | None = Form(None),
):
    from .specialists.delivery_risk import assess_delivery_risk

    _samples_only(sample)
    job = _new_job("delivery-risk", "delivery_risk")
    if sample:
        s = SAMPLE_SETS["delivery-risk"]
        sched = _sample_path(job, s["schedule"])
        po = _sample_path(job, s["pos"])
        ups = [_sample_path(job, u) for u in s["updates"]]
        as_of = as_of or s["as_of"]
        project = project or "Project Alpha"
    else:
        if not schedule or not pos:
            raise HTTPException(400, "Upload a schedule export and a PO log")
        sched = await _save_upload(job, schedule)
        po = await _save_upload(job, pos)
        ups = [await _save_upload(job, u) for u in (updates or []) if u.filename]
    _launch(job, assess_delivery_risk(sched, po, ups, as_of=as_of or None, project=project or None, tracker=job.tracker))
    return {"job_id": job.id}


@app.post("/api/jobs/package")
async def start_package(
    sample: str | None = Form(None),
    bid_job: str | None = Form(None),
    submittal_jobs: str | None = Form(None),
    delivery_job: str | None = Form(None),
):
    """Cross-check one package across the three specialists: either the Project Alpha sample (runs all three),
    or the results of jobs already run in the other tabs."""
    from .schemas import BidLevelingReport, ComplianceReport, DeliveryRiskReport, DocumentInfo
    from .specialists.package_check import check_package

    job = _new_job("package", "package_check")

    def finish(bids, subs, dr):
        rep = check_package(bids, subs, dr)
        inputs: dict[str, DocumentInfo] = {}
        for r in [bids, *subs, *([dr] if dr else [])]:
            for d in r.run.inputs:
                inputs.setdefault(d.file, d)
        rep.run = job.tracker.run_info(list(inputs.values()))
        n = len(rep.findings)
        job.tracker.log(f"Cross-checked bids x submittal x delivery: {n} finding(s). {rep.verdict}")
        rep.run.steps = list(job.tracker.steps)
        return rep

    if sample:
        from .specialists.bid_leveling import level_bids
        from .specialists.compliance import check_submittal
        from .specialists.delivery_risk import assess_delivery_risk

        b, c, d = SAMPLE_SETS["bid-leveling"], SAMPLE_SETS["compliance"], SAMPLE_SETS["delivery-risk"]
        bid_paths = [_sample_path(job, x) for x in b["bids"]]
        scope_path = _sample_path(job, b["scope"])
        spec = _sample_path(job, c["spec"])
        sub_sets = [[_sample_path(job, x) for x in c["submittals"]]] + [[_sample_path(job, x) for x in v] for v in c["alternates"].values()]
        sched, po = _sample_path(job, d["schedule"]), _sample_path(job, d["pos"])
        ups = [_sample_path(job, u) for u in d["updates"]]

        async def go():
            t = job.tracker
            t.log("Running the three specialists on the same package: bids, product data, deliveries")
            bids, dr, *subs = await asyncio.gather(
                level_bids(bid_paths, scope_file=scope_path, tracker=t),
                assess_delivery_risk(sched, po, ups, as_of=d["as_of"], project="Project Alpha", tracker=t),
                *(check_submittal(spec, s, tracker=t) for s in sub_sets),
            )
            return finish(bids, subs, dr)
    else:
        def result_of(jid: str | None, kind: str):
            j = JOBS.get(jid or "")
            if j is None or j.kind != kind or j.status != "done":
                return None
            job.files.update(j.files)
            return j.result

        braw = result_of(bid_job, "bid-leveling")
        if braw is None:
            raise HTTPException(400, "Run bid leveling first (or use the sample)")
        sraws = [r for r in (result_of(x.strip(), "compliance") for x in (submittal_jobs or "").split(",") if x.strip()) if r]
        draw = result_of(delivery_job, "delivery-risk")

        async def go():
            return finish(BidLevelingReport.model_validate(braw), [ComplianceReport.model_validate(s) for s in sraws],
                          DeliveryRiskReport.model_validate(draw) if draw else None)

    _launch(job, go())
    return {"job_id": job.id}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    job = JOBS.get(job_id)
    if job is None:
        raise HTTPException(404, "Unknown job")
    return {"id": job.id, "kind": job.kind, "status": job.status, "steps": job.tracker.steps,
            "error": job.error, "result": job.result if job.status == "done" else None}


def _doc(job: Job, file: str) -> Document:
    if file not in job.docs:
        path = job.files.get(file)
        if path is None:
            raise HTTPException(404, f"No file {file!r} in this run")
        job.docs[file] = load_document(path)
    return job.docs[file]


@app.get("/api/jobs/{job_id}/source")
def source(job_id: str, file: str, locator: str):
    """The cited chunk, plus its neighbours for context."""
    job = JOBS.get(job_id) or HTTPException(404, "Unknown job")
    if isinstance(job, HTTPException):
        raise job
    doc = _doc(job, file)
    chunk = doc.chunk(locator)
    if chunk is None:
        raise HTTPException(404, f"No locator {locator!r} in {file}")
    idx = doc.chunks.index(chunk)
    context = doc.chunks[max(0, idx - 3): idx + 4] if doc.kind != "pdf" else [chunk]
    return {"file": doc.file, "kind": doc.kind, "locator": chunk.loc, "page": chunk.page,
            "chunks": [{"locator": c.loc, "text": c.text, "is_cited": c is chunk} for c in context]}


@app.get("/api/jobs/{job_id}/page.png")
def page_png(job_id: str, file: str, page: int, q: str | None = None):
    job = JOBS.get(job_id)
    if job is None:
        raise HTTPException(404, "Unknown job")
    doc = _doc(job, file)
    try:
        png = render_page_png(doc, page, dpi=110, highlight=q)
    except (ValueError, IndexError) as e:
        raise HTTPException(400, str(e))
    return Response(png, media_type="image/png", headers={"Cache-Control": "max-age=3600"})


@app.get("/api/jobs/{job_id}/file")
def raw_file(job_id: str, file: str):
    job = JOBS.get(job_id)
    if job is None or file not in job.files:
        raise HTTPException(404, "Unknown file")
    return FileResponse(job.files[file], filename=file)


@app.exception_handler(MissingAPIKey)
def _no_key(_, exc):
    return JSONResponse({"error": str(exc)}, status_code=400)

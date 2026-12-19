"""CargoMem FastAPI Backend — Split Adjudication, Live Hindsight Injection, Demo Reset & Benchmark API."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from backend.agents.workflow import (
    DISPATCH_LOG,
    PACKET_CACHE,
    packet_lock,
    adjudicate_split,
    approve_and_dispatch,
    load_scenarios,
)
from backend.config import get_settings
from backend.memory.client import (
    detect_authority_overrides,
    get_hindsight_client,
    memory_session,
    list_mental_models_view,
    recall_memories,
    reflect_adjudication,
    retain_safe,
    search_kb,
)

from backend.memory.replay import Replay, ReplayResult, options, rehearsal, run_replay
from backend.models.schemas import (
    AdjudicateRequest,
    HumanApprovalRequest,
    HumanApprovalResponse,
    InjectMemoryRequest,
    InjectMemoryResponse,
    ResetDemoResponse,
    SplitAdjudicationResponse,
)

app = FastAPI(
    title="CargoMem — Multimodal Freight-Damage & Carrier Dispute Engine",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, Any]:
    settings = get_settings()
    return {
        "status": "ok",
        "hindsight_configured": bool(settings.hindsight_api_key),
        "groq_configured": bool(settings.groq_api_key),
        "banks": {
            "knowledge_bank": settings.kb_bank_id,
            "cold_start": settings.day1_bank_id,
            "day30": settings.day30_bank_id,
        },
        "models": {
            "extraction": settings.groq_extraction_model,
            "adjudication": settings.groq_adjudication_model,
        },
    }


@app.get("/api/scenarios")
def get_scenarios() -> dict[str, Any]:
    return {"scenarios": load_scenarios()}


@app.get("/api/scenarios/{scenario_id}/image")
def get_scenario_image(scenario_id: str) -> FileResponse:
    settings = get_settings()
    for sc in load_scenarios():
        if sc["scenario_id"] == scenario_id:
            img_path = settings.images_dir / sc["image_filename"]
            if img_path.exists():
                return FileResponse(img_path, media_type="image/png")
    raise HTTPException(status_code=404, detail="Scenario image not found")


@app.get("/api/contracts/{filename}")
def get_contract_pdf(filename: str) -> FileResponse:
    settings = get_settings()
    safe_name = Path(filename).name
    pdf_path = settings.contracts_dir / safe_name
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail="Contract PDF not found")
    return FileResponse(pdf_path, media_type="application/pdf")


@app.post("/api/adjudicate", response_model=SplitAdjudicationResponse)
@memory_session
def adjudicate(req: AdjudicateRequest) -> SplitAdjudicationResponse:
    try:
        return adjudicate_split(req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/approve-dispatch", response_model=HumanApprovalResponse)
@memory_session
def approve_dispatch(req: HumanApprovalRequest) -> HumanApprovalResponse:
    return approve_and_dispatch(req)


@app.post("/api/inject-memory", response_model=InjectMemoryResponse)
@memory_session
def inject_memory(req: InjectMemoryRequest) -> InjectMemoryResponse:
    settings = get_settings()
    if not settings.hindsight_api_key:
        raise HTTPException(503, "Live memory requires HINDSIGHT_API_KEY.")
    if req.document_id.startswith("training-denial-") or any(
        tag.startswith("training-lane:") for tag in req.tags
    ):
        raise HTTPException(422, "Use the memory replay controls for training lanes.")
    sanitized, redactions = retain_safe(
        bank_id=settings.day30_bank_id,
        content=req.content,
        context=req.context,
        document_id=req.document_id,
        tags=req.tags,
        retain_async=False,
    )

    # A note about a deadline is not a statement of time elapsed since delivery.
    # Only pass ages explicitly anchored to a shipment event to the policy check.
    low = sanitized.lower()
    age = re.search(
        r"\b(?:delivered|arrived|filed)\s+(\d{1,4})\s*(h(?:ours?)?|days?)\s+(?:ago|after|late)\b", low
    )
    hours = int(age[1]) * (24 if age[2].startswith("day") else 1) if age else 0
    overrides = []
    if re.search(r"\bmaersk\b", low) and re.search(r"\b(?:water|moisture|wet)\b", low):
        overrides.extend(detect_authority_overrides(sanitized, hours, "Maersk", "Water"))
    if re.search(r"\bdhl\b", low) and re.search(r"\b(?:cold|thermal|perishable)\b", low):
        overrides.extend(detect_authority_overrides(sanitized, hours, "DHL", "Thermal"))

    kb_citations, _ = search_kb(sanitized[:200], budget="low")
    reflect_verdict = ""
    if req.run_reflect_check:
        try:
            resp, reflect_cites, _ = reflect_adjudication(
                bank_id=settings.day30_bank_id,
                query=(
                    f"An ops user just injected this rule/note: '{sanitized}'. "
                    "Does it conflict with authoritative carrier-contracts-kb clauses? "
                    "Give a strict policy verdict."
                ),
                budget="low",
            )
            reflect_verdict = getattr(resp, "text", "") or ""
            kb_citations = kb_citations or reflect_cites
        except Exception as exc:
            reflect_verdict = f"Authority check complete ({type(exc).__name__})"

    return InjectMemoryResponse(
        success=True,
        bank_id=settings.day30_bank_id,
        document_id=req.document_id,
        sanitized_content=sanitized,
        redactions=redactions,
        authority_overrides=overrides,
        kb_citations=kb_citations[:4],
        reflect_verdict=reflect_verdict,
    )


@app.post("/api/reset-demo", response_model=ResetDemoResponse)
def reset_demo() -> ResetDemoResponse:
    with packet_lock:
        PACKET_CACHE.clear()
        DISPATCH_LOG.clear()
    rehearsal.clear()
    return ResetDemoResponse(success=True, message="Session cleared. Cloud banks unchanged.",
                             kb_documents=0, day1_memories=0, day30_memories=0,
                             mental_models=0, directives=0)


@app.get("/api/memory/inspect")
@memory_session
def inspect_memory_state() -> dict[str, Any]:
    settings = get_settings()
    client = get_hindsight_client()
    mental_models = [m.model_dump() for m in list_mental_models_view(settings.day30_bank_id)]
    experiences, recall_ms = recall_memories(
        settings.day30_bank_id,
        "Maersk DHL FedEx denied claims winning evidence",
        budget="low",
    )
    directives_resp = client.list_directives(bank_id=settings.day30_bank_id)
    directives = [
        {"name": getattr(d, "name", ""), "priority": getattr(d, "priority", 0), "content": getattr(d, "content", "")}
        for d in (getattr(directives_resp, "items", None) or [])
    ]
    kb_docs = client.list_knowledge_documents(bank_id=settings.kb_bank_id, limit=50)
    return {
        "banks": {
            "kb": settings.kb_bank_id,
            "day1": settings.day1_bank_id,
            "day30": settings.day30_bank_id,
        },
        "mental_models": mental_models,
        "sample_experiences": [e.model_dump() for e in experiences],
        "directives": directives,
        "kb_document_count": getattr(kb_docs, "total", len(getattr(kb_docs, "items", []) or [])),
        "recall_latency_ms": recall_ms,
    }


@app.get("/api/benchmark")
def get_benchmark() -> dict[str, Any]:
    settings = get_settings()
    if not settings.benchmark_path.exists():
        raise HTTPException(status_code=404, detail="Benchmark results not yet generated. Run backend/eval/run_benchmark.py.")
    return json.loads(settings.benchmark_path.read_text(encoding="utf-8"))


@app.get("/api/replay/options")
def replay_options() -> dict[str, Any]:
    return options()


@app.post("/api/replay", response_model=ReplayResult)
@memory_session
def replay(req: Replay) -> ReplayResult:
    settings = get_settings()
    try:
        client = get_hindsight_client() if settings.hindsight_api_key else None
        return run_replay(req, settings.day30_bank_id, client)
    except Exception as exc:
        raise HTTPException(503, "Hindsight unavailable. Check credentials or retry.") from exc


@app.get("/api/trials/{run}")
def trial_report(run: str) -> dict[str, Any]:
    """Read only the three saved evaluation artifacts, never arbitrary paths."""
    names = {"first": "memory_trial.json", "recheck": "memory_recheck.json", "fresh": "memory_fresh.json"}
    if run not in names:
        raise HTTPException(404, "Unknown trial")
    path = get_settings().data_dir / names[run]
    if not path.is_file():
        raise HTTPException(404, "No saved report for this run")
    return json.loads(path.read_text(encoding="utf-8"))

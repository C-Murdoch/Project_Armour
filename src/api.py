"""Project Armour — HTTP API.

Exposes the deterministic verification layer over a small REST surface,
suitable for embedding in a compliance workflow or front-end.

Endpoints
---------
GET  /health                     Liveness probe.
POST /audit                      Audit a single (source, output) pair → JSON.
POST /audit/report               Same input, returns a self-contained HTML report.
POST /generate                   (Optional) Run an LLM panel call. Requires API keys.
GET  /verdicts                   Reference: list of verdict types and their meaning.

Run locally:
    uvicorn api:app --reload --port 8080
        (from inside src/)
or:
    armour serve --port 8080
"""

from __future__ import annotations

import os
from typing import Literal

from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from V1 import (
    WEIGHT_PROFILES,
    parse_source_document,
    run_foundation_pipeline,
)
from report import render_report

# Optional — only needed for /generate
try:
    from llm_panel import MODELS, call_model
    _PANEL_AVAILABLE = True
except Exception:
    MODELS, call_model = {}, None  # type: ignore
    _PANEL_AVAILABLE = False


VERSION = "0.1.0"


# ─── Request/response models ────────────────────────────────────────────────

class AuditRequest(BaseModel):
    source: str = Field(..., description="The source document text (transcript / 8-K / release).")
    output: str = Field(..., description="The LLM-generated text to verify.")
    profile: Literal["compliance", "balanced", "research"] = "compliance"


class GenerateRequest(BaseModel):
    transcript: str
    model: str = Field(..., description="Model key from /models, e.g. 'gpt4o', 'claude'.")
    task: Literal["summary", "analysis"] = "summary"


# ─── App ────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Project Armour",
    description="Deterministic verification layer for AI-generated financial analysis.",
    version=VERSION,
)

# Permissive CORS for internal/embed use; tighten in production.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    return {
        "ok": True,
        "version": VERSION,
        "panel_available": _PANEL_AVAILABLE,
        "profiles": list(WEIGHT_PROFILES.keys()),
    }


@app.get("/verdicts")
def verdicts() -> dict:
    return {
        "verdicts": [
            {"key": "pass",                 "meaning": "Claim restates a fact present in the source."},
            {"key": "derived_pass",         "meaning": "Claim derives a value from the source via verifiable arithmetic."},
            {"key": "minor_drift",          "meaning": "Claim is grounded but contains small wording or rounding drift."},
            {"key": "inference_unanchored", "meaning": "Reasonable inference but no specific source sentence anchors it."},
            {"key": "inference_unverified", "meaning": "Inference whose factual basis could not be deterministically verified."},
            {"key": "fail",                 "meaning": "Claim conflicts with or misstates source material."},
            {"key": "fabrication",          "meaning": "Claim asserts entities, numbers, or events absent from the source."},
        ],
        "origins": [
            {"key": "restatement", "meaning": "Direct restatement of source content."},
            {"key": "derived",     "meaning": "Computed from source via arithmetic."},
            {"key": "inference",   "meaning": "Author-supplied interpretation."},
            {"key": "fabrication", "meaning": "Content with no detectable source backing."},
        ],
    }


@app.get("/models")
def models() -> dict:
    if not _PANEL_AVAILABLE:
        return {"available": False, "models": []}
    return {
        "available": True,
        "models": [
            {"key": k, "label": v["label"], "provider": v["provider"]}
            for k, v in MODELS.items()
        ],
    }


@app.post("/audit")
def audit(req: AuditRequest) -> dict:
    if not req.source.strip() or not req.output.strip():
        raise HTTPException(400, "Both 'source' and 'output' must be non-empty.")
    # Pre-parse so we could later reuse facts across multiple outputs in one request.
    facts = parse_source_document(req.source)
    return run_foundation_pipeline(
        req.source, req.output,
        weight_profile=req.profile, source_facts=facts,
    )


@app.post("/audit/report")
def audit_report(req: AuditRequest) -> Response:
    if not req.source.strip() or not req.output.strip():
        raise HTTPException(400, "Both 'source' and 'output' must be non-empty.")
    facts = parse_source_document(req.source)
    result = run_foundation_pipeline(
        req.source, req.output,
        weight_profile=req.profile, source_facts=facts,
    )
    html = render_report(result, title="Audit", version=VERSION)
    return Response(content=html, media_type="text/html")


@app.post("/generate")
def generate(req: GenerateRequest) -> dict:
    if not _PANEL_AVAILABLE:
        raise HTTPException(503, "LLM panel not available in this deployment.")
    if req.model not in MODELS:
        raise HTTPException(400, f"Unknown model '{req.model}'. See /models.")
    from V1 import generate_analysis_request, generate_summary_request
    prompt_fn = generate_summary_request if req.task == "summary" else generate_analysis_request
    out = call_model(req.model, prompt_fn(req.transcript))
    return {"model": req.model, "task": req.task, "output": out}


def serve(host: str = "127.0.0.1", port: int = 8080) -> None:
    """Start the server (used by `armour serve`)."""
    import uvicorn
    uvicorn.run(app, host=host, port=port, log_level="info")

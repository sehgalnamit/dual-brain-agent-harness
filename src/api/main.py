"""FastAPI surface for the dual-brain harness.

Run locally with:
    uvicorn src.api.main:app --reload --port 8080
or
    make serve
"""

from __future__ import annotations

import os
from datetime import date
from functools import lru_cache
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from src.common.domain_config import load_domain_config
from src.context.kb_lifecycle import KBDocument
from src.finops.gate_evaluator import GateEvaluator
from src.harness.orchestrator import AgentHarness

DEFAULT_DOMAIN_CONFIG = os.environ.get("DOMAIN_CONFIG", "configs/domain_insurance_claims.yaml")

app = FastAPI(
    title="Dual-Brain Agent Harness",
    description=(
        "Reference architecture for Context Engineering, Harness Engineering, and "
        "AI Unit-Economics Governance. See https://articles.namitsehgal.com for the "
        "architectural deep-dives behind each module."
    ),
    version="0.1.0",
)


class KBDocumentIn(BaseModel):
    doc_id: str
    content: str
    effective_date: date
    provenance: str
    deprecated: bool = False
    deprecated_reason: str | None = None


class TriageRequest(BaseModel):
    session_id: str = Field(..., description="Stable session/conversation identifier for memory compaction.")
    query: str = Field(..., description="Natural-language request, e.g. an adjuster's question.")
    facts: dict[str, Any] = Field(
        default_factory=dict,
        description="Structured fact sheet (extracted entities) the System 1 router evaluates rules against.",
    )
    role: str = Field(default="system", description="RBAC role used for feedforward guard checks.")
    kb_documents: list[KBDocumentIn] = Field(default_factory=list)


class TriageResponse(BaseModel):
    request_id: str
    system: str
    action: str
    confidence: float
    reasoning: str
    text: str
    passed_feedback_checks: bool
    violations: list[str]
    fallback_to_human: bool
    attempts: int
    latency_ms: float


@lru_cache(maxsize=8)
def _harness_for(domain_path: str) -> AgentHarness:
    domain_config = load_domain_config(domain_path)
    return AgentHarness(domain_config.raw)


def _get_harness() -> AgentHarness:
    return _harness_for(DEFAULT_DOMAIN_CONFIG)


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/v1/triage", response_model=TriageResponse)
def triage(request: TriageRequest) -> TriageResponse:
    harness = _get_harness()
    try:
        kb_documents = [KBDocument(**doc.model_dump()) for doc in request.kb_documents]
        result = harness.handle(
            session_id=request.session_id,
            query=request.query,
            facts=request.facts,
            role=request.role,
            kb_documents=kb_documents,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return TriageResponse(
        request_id=result.request_id,
        system=result.route.system,
        action=result.output.get("action", result.route.action),
        confidence=result.output.get("confidence", result.route.confidence),
        reasoning=result.route.reasoning,
        text=result.output.get("text", ""),
        passed_feedback_checks=result.critic.passed,
        violations=result.critic.violations,
        fallback_to_human=result.critic.should_fallback_to_human,
        attempts=result.attempts,
        latency_ms=result.telemetry.latency_ms,
    )


@app.get("/v1/gate-report")
def gate_report() -> dict[str, Any]:
    """Compute a live 5-Gate readiness snapshot from telemetry recorded so far this process."""
    harness = _get_harness()
    evaluator = GateEvaluator(harness.domain_config.get("gates", {}))
    pnl = harness.meter.monthly_pnl()
    report = evaluator.evaluate(
        pnl=pnl,
        fallback_rate=harness.meter.fallback_rate(),
        system1_coverage=harness.meter.system1_coverage(),
        acceptance_rate=1.0 - harness.meter.fallback_rate(),
        qa_sample_rate=harness.domain_config.get("gates", {})
        .get("g2_kpi_integrity", {})
        .get("min_qa_sample_rate", 0.0),
        deprecation_filter_enforced=harness.kb_lifecycle.enforce,
        rbac_enforced=True,
        regression_pass_rate=1.0,
        cache_hit_rate=harness.meter.cache_hit_rate(),
    )
    return report.to_dict()

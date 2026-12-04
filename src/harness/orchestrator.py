"""Orchestrator: wires Context Engineering + Harness Engineering + FinOps into one request path.

This is the single integration point the FastAPI app, CLI, and eval suite all
call through -- the architectural "cohesion" the whole repo demonstrates:
one request flows deterministically through compile -> route -> guard ->
execute -> verify -> meter, with every layer driven by the same domain
config.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from src.context.kb_lifecycle import KBDocument, KBLifecycleFilter
from src.context.memory_manager import MemoryManager
from src.context.semantic_compiler import SemanticCompiler
from src.finops.meter import RequestTelemetry, UnitEconomicsMeter
from src.harness.feedback_sensors import CriticResult, FeedbackSensors
from src.harness.feedforward_guards import FeedforwardGuards, RBACViolation
from src.harness.router import DualBrainRouter, RouteDecision
from src.providers.base import LLMProvider
from src.providers.registry import get_provider

__all__ = ["AgentHarness", "HarnessResult"]


@dataclass
class HarnessResult:
    request_id: str
    route: RouteDecision
    output: dict[str, Any]
    critic: CriticResult
    attempts: int
    telemetry: RequestTelemetry


class AgentHarness:
    """Ties the context, harness, and finops layers together for a single domain."""

    def __init__(
        self,
        domain_config: dict[str, Any],
        provider: LLMProvider | None = None,
        memory: MemoryManager | None = None,
        meter: UnitEconomicsMeter | None = None,
        simulate_approve_all: bool = False,
        disable_deprecation_filter: bool = False,
    ) -> None:
        self.domain_config = domain_config
        self.simulate_approve_all = simulate_approve_all
        self.disable_deprecation_filter = disable_deprecation_filter

        self.memory = memory or MemoryManager()
        self.meter = meter or UnitEconomicsMeter(domain_config.get("finops", {}))
        self.compiler = SemanticCompiler(domain_config)
        self.router = DualBrainRouter(domain_config)
        self.guards = FeedforwardGuards(domain_config)
        self.feedback = FeedbackSensors(
            domain_config,
            max_retries=domain_config.get("routing", {}).get("system2", {}).get("max_retries", 2),
            simulate_approve_all=simulate_approve_all,
        )

        deprecation_cfg = domain_config.get("policy", {}).get("deprecation", {})
        self.kb_lifecycle = KBLifecycleFilter(
            max_document_age_days=deprecation_cfg.get("max_document_age_days", 365),
            enforce=deprecation_cfg.get("enforce", True) and not disable_deprecation_filter,
        )

        provider_spec = domain_config.get("routing", {}).get("system2", {}).get("provider", "local_stub")
        self.provider = provider or get_provider(provider_spec)

    def handle(
        self,
        session_id: str,
        query: str,
        facts: dict[str, Any],
        role: str = "system",
        kb_documents: Sequence[KBDocument] = (),
    ) -> HarnessResult:
        request_id = str(uuid.uuid4())
        self.memory.append(session_id, "user", query)
        working_memory = self.memory.compact(session_id, query)

        filtered_docs = self.kb_lifecycle.filter(kb_documents, as_of=date.today())
        compiled_context = self.compiler.compile(query, working_memory, filtered_docs)

        route = self.router.route(query, facts)

        # "escalate" is an internal routing signal, not a tool: the actual tool invoked on the
        # System 2 path is "draft_decision". RBAC must be checked against the tool that will
        # really execute, not the router's intermediate action label.
        tool_to_check = route.action if route.system == "system1" else "draft_decision"
        try:
            self.guards.check_rbac(role, tool_to_check)
        except RBACViolation:
            route = RouteDecision(
                system=route.system,
                action="deny",
                confidence=1.0,
                reasoning=f"RBAC denied role '{role}' for action '{tool_to_check}'.",
                latency_ms=route.latency_ms,
            )

        attempt = 0
        output: dict[str, Any]
        critic = CriticResult(passed=True)

        if route.system == "system1" or route.action == "deny":
            output = {
                "action": route.action,
                "confidence": route.confidence,
                "text": f"System 1 deterministic decision: {route.action} ({route.reasoning})",
                "cited_documents": filtered_docs,
            }
            critic = self.feedback.evaluate(output, {"expected_action": route.action}, attempt=0)
        else:
            while True:
                prompt = compiled_context.as_prompt_block() + f"\n\n## Query\n{query}"
                response = self.provider.complete(prompt)
                confidence = _derive_confidence(response.text, attempt)
                output = {
                    "action": "draft_decision",
                    "confidence": confidence,
                    "text": response.text,
                    "cited_documents": filtered_docs,
                    "provider_response": response,
                }
                critic = self.feedback.evaluate(output, {"expected_action": "draft_decision"}, attempt=attempt)
                if critic.passed or critic.should_fallback_to_human:
                    break
                attempt += 1

        handling_minutes = self._handling_minutes(route, critic)
        telemetry = self._build_telemetry(request_id, route, output, critic, handling_minutes)
        self.meter.record(telemetry)
        self.memory.append(session_id, "assistant", output.get("text", ""))

        return HarnessResult(
            request_id=request_id,
            route=route,
            output=output,
            critic=critic,
            attempts=attempt + 1,
            telemetry=telemetry,
        )

    def _handling_minutes(self, route: RouteDecision, critic: CriticResult) -> float:
        finops = self.domain_config.get("finops", {})
        baseline = finops.get("baseline_handling_minutes", 8.0)
        ai_assisted = finops.get("ai_assisted_handling_minutes", baseline)
        if critic.should_fallback_to_human or route.action == "deny":
            return baseline
        return ai_assisted if route.system == "system1" else ai_assisted + 0.5

    def _build_telemetry(
        self,
        request_id: str,
        route: RouteDecision,
        output: dict[str, Any],
        critic: CriticResult,
        handling_minutes: float,
    ) -> RequestTelemetry:
        finops = self.domain_config.get("finops", {})
        provider_response = output.get("provider_response")
        if provider_response is not None:
            input_tokens = provider_response.input_tokens
            output_tokens = provider_response.output_tokens
            thinking_tokens = provider_response.thinking_tokens
            latency_ms = provider_response.latency_ms + route.latency_ms
            variable_cost = finops.get("variable_cost_per_request_usd", 0.0)
        else:
            input_tokens = 0
            output_tokens = 0
            thinking_tokens = 0
            latency_ms = route.latency_ms
            variable_cost = finops.get("variable_cost_per_request_usd", 0.0) * 0.1  # System 1 is near-free

        return RequestTelemetry(
            request_id=request_id,
            system=route.system,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            thinking_tokens=thinking_tokens,
            latency_ms=latency_ms,
            fallback_to_human=critic.should_fallback_to_human,
            handling_minutes=handling_minutes,
            variable_cost_usd=variable_cost,
        )


def _derive_confidence(text: str, attempt: int) -> float:
    """Deterministic pseudo-confidence derived from response text, improving with retries.

    Stands in for a real calibrated confidence score from a model/critic;
    kept deterministic so tests and demos are reproducible without a live model.
    """
    digest_component = sum(ord(c) for c in text[-16:]) % 100 / 100.0
    base = 0.35 + 0.5 * digest_component
    return min(0.97, base + 0.15 * attempt)

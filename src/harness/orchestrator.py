"""Orchestrator: wires Context Engineering + Harness Engineering + FinOps into one request path.

This is the single integration point the FastAPI app, CLI, and eval suite all
call through -- the architectural "cohesion" the whole repo demonstrates:
one request flows deterministically through compile -> route -> guard ->
execute -> verify -> meter, with every layer driven by the same domain
config.

Also wires in the Claude-inspired additions documented in ``AGENTS.md``:
prompt-cache/thinking-budget-aware provider calls, the session-level
``LoopGovernor`` circuit breaker, optional long-term memory + context
editing, and optional Agent-Skills-style lazy KB augmentation.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from src.context.kb_lifecycle import KBDocument, KBLifecycleFilter
from src.context.long_term_memory import LongTermMemoryStore
from src.context.memory_manager import MemoryManager
from src.context.semantic_compiler import SemanticCompiler
from src.context.skill_loader import SkillLoader
from src.finops.meter import RequestTelemetry, UnitEconomicsMeter, estimate_variable_cost_usd
from src.harness.feedback_sensors import CriticResult, FeedbackSensors
from src.harness.feedforward_guards import FeedforwardGuards, RBACViolation
from src.harness.loop_governor import LoopGovernor, LoopGovernorConfig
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
        loop_governor: LoopGovernor | None = None,
        long_term_memory: LongTermMemoryStore | None = None,
        skill_loader: SkillLoader | None = None,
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
        self.loop_governor = loop_governor or LoopGovernor(LoopGovernorConfig.from_domain_config(domain_config))
        self.long_term_memory = long_term_memory
        self.skill_loader = skill_loader

        deprecation_cfg = domain_config.get("policy", {}).get("deprecation", {})
        self.kb_lifecycle = KBLifecycleFilter(
            max_document_age_days=deprecation_cfg.get("max_document_age_days", 365),
            enforce=deprecation_cfg.get("enforce", True) and not disable_deprecation_filter,
        )

        system2_cfg = domain_config.get("routing", {}).get("system2", {})
        provider_spec = system2_cfg.get("provider", "local_stub")
        self.provider = provider or get_provider(provider_spec)
        self.thinking_budget_tokens: int | None = system2_cfg.get("thinking_budget_tokens")
        self.effort: str | None = system2_cfg.get("effort")

        context_editing_cfg = domain_config.get("harness", {}).get("context_editing", {})
        self._context_editing_trigger_tokens: int | None = context_editing_cfg.get("trigger_tokens")
        self._context_editing_keep_last: int = context_editing_cfg.get("keep_last", 3)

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
        self._apply_context_editing(session_id)
        working_memory = self.memory.compact(session_id, query)

        kb_documents = self._augment_with_skill_reference(query, kb_documents)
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
        elif self.loop_governor.is_session_budget_exceeded(session_id):
            output = {
                "action": "fallback_to_human",
                "confidence": 0.0,
                "text": "Session System 2 hop/cost budget exceeded; escalating to human review.",
                "cited_documents": filtered_docs,
            }
            critic = CriticResult(
                passed=False,
                violations=["loop_governor: session System 2 hop/cost budget exceeded"],
                should_retry=False,
                should_fallback_to_human=True,
            )
        else:
            request_start = time.perf_counter()
            output = {
                "action": "draft_decision",
                "confidence": 0.0,
                "text": "Per-request wall-clock budget exceeded before any model call could complete.",
                "cited_documents": filtered_docs,
            }
            critic = CriticResult(
                passed=False,
                violations=["loop_governor: per-request wall-clock budget exceeded"],
                should_retry=False,
                should_fallback_to_human=True,
            )
            while not self.loop_governor.is_wall_clock_exceeded(time.perf_counter() - request_start):
                prompt = compiled_context.as_prompt_block() + f"\n\n## Query\n{query}"
                response = self.provider.complete(
                    prompt,
                    thinking_budget_tokens=self.thinking_budget_tokens,
                    effort=self.effort,
                )
                hop_cost = estimate_variable_cost_usd(
                    self.domain_config.get("finops", {}),
                    system="system2",
                    input_tokens=response.input_tokens,
                    output_tokens=response.output_tokens,
                    cache_creation_tokens=response.cache_creation_tokens,
                    cache_read_tokens=response.cache_read_tokens,
                )
                self.loop_governor.record_hop(session_id, "system2", hop_cost)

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

            self.memory.record_tool_result(session_id, "draft_decision", output.get("text", ""))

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

    def memory_write(self, role: str, relative_path: str, content: str, *, append: bool = False) -> None:
        """RBAC-gated write to the long-term memory store (the "memory tool" -- see
        src/context/long_term_memory.py). Requires a role with the ``memory_write`` tool."""
        if self.long_term_memory is None:
            raise RuntimeError("No long_term_memory store configured for this AgentHarness.")
        self.guards.check_rbac(role, "memory_write")
        self.long_term_memory.write(relative_path, content, append=append)

    def memory_read(self, role: str, relative_path: str) -> str:
        """RBAC-gated read from the long-term memory store."""
        if self.long_term_memory is None:
            raise RuntimeError("No long_term_memory store configured for this AgentHarness.")
        self.guards.check_rbac(role, "memory_read")
        return self.long_term_memory.read(relative_path)

    def _apply_context_editing(self, session_id: str) -> None:
        """Clear stale tool results once configured, snapshotting them to long-term
        memory first if one is configured -- mirrors Claude's context-editing +
        memory-tool pairing (see src/context/memory_manager.py docstring)."""
        if not self._context_editing_trigger_tokens:
            return
        cleared = self.memory.apply_context_editing(
            session_id,
            trigger_tokens=self._context_editing_trigger_tokens,
            keep_last=self._context_editing_keep_last,
        )
        if cleared and self.long_term_memory is not None:
            snapshot = "\n\n".join(f"[{result.tool_name}] {result.content}" for result in cleared)
            self.long_term_memory.write(
                f"sessions/{session_id}/cleared_tool_results.log", snapshot + "\n\n", append=True
            )

    def _augment_with_skill_reference(
        self, query: str, kb_documents: Sequence[KBDocument]
    ) -> Sequence[KBDocument]:
        """If a SkillLoader is configured and the query matches a skill, lazily append
        that skill's bundled reference.md as an extra KBDocument -- Agent Skills' third
        level of progressive disclosure, reusing the existing KB/deprecation plumbing."""
        if self.skill_loader is None:
            return kb_documents
        relevant = self.skill_loader.select_relevant(query)
        if relevant is None:
            return kb_documents
        try:
            reference_text = self.skill_loader.load_reference(relevant.skill_id, "reference.md")
        except FileNotFoundError:
            return kb_documents
        skill_doc = KBDocument(
            doc_id=f"skill:{relevant.skill_id}:reference",
            content=reference_text,
            effective_date=date.today(),
            provenance=f"skill:{relevant.path}",
        )
        return [*kb_documents, skill_doc]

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
            cache_creation_tokens = provider_response.cache_creation_tokens
            cache_read_tokens = provider_response.cache_read_tokens
            latency_ms = provider_response.latency_ms + route.latency_ms
            variable_cost = estimate_variable_cost_usd(
                finops,
                system=route.system,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cache_creation_tokens=cache_creation_tokens,
                cache_read_tokens=cache_read_tokens,
            )
        else:
            input_tokens = 0
            output_tokens = 0
            thinking_tokens = 0
            cache_creation_tokens = 0
            cache_read_tokens = 0
            latency_ms = route.latency_ms
            variable_cost = estimate_variable_cost_usd(finops, system="system1")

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
            cache_creation_tokens=cache_creation_tokens,
            cache_read_tokens=cache_read_tokens,
        )


def _derive_confidence(text: str, attempt: int) -> float:
    """Deterministic pseudo-confidence derived from response text, improving with retries.

    Stands in for a real calibrated confidence score from a model/critic;
    kept deterministic so tests and demos are reproducible without a live model.
    """
    digest_component = sum(ord(c) for c in text[-16:]) % 100 / 100.0
    base = 0.35 + 0.5 * digest_component
    return min(0.97, base + 0.15 * attempt)

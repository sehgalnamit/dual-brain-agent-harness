"""Session-level loop governor: a circuit breaker independent of per-request retries.

``src/harness/feedback_sensors.py`` already bounds *retries within one request*
(``max_retries``). That alone does not stop a long-running session from
racking up unbounded System 2 escalations, cost, or wall-clock time across
*many* requests -- exactly the "unbounded agent loops" failure mode this
repo's thesis names as bottleneck #2.

Anthropic's own agent harness takes the same approach: Claude Code hard-caps
sub-agent delegation depth (three layers below the main conversation by
default) and manages the context budget/auto-compaction independently of any
single tool call's retry logic. This module is the equivalent session-level
guardrail for this harness: a hop cap, a cumulative-cost cap, and a
per-request wall-clock cap, all enforced independently of (and in addition
to) ``FeedbackSensors``'s retry cap.

On any budget breach the governor does not raise into the caller's hot path;
``AgentHarness`` treats a breach exactly like a feedback-sensor fallback (see
``orchestrator.py``) -- it fails safe to a human, it does not crash.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

__all__ = ["LoopGovernor", "LoopGovernorConfig", "SessionLoopState"]


@dataclass
class LoopGovernorConfig:
    max_system2_hops_per_session: int = 50
    max_cumulative_cost_usd_per_session: float = 50.0
    max_wall_clock_seconds_per_request: float = 30.0

    @classmethod
    def from_domain_config(cls, domain_config: dict[str, Any]) -> LoopGovernorConfig:
        cfg = domain_config.get("harness", {}).get("loop_governor", {})
        defaults = cls()
        return cls(
            max_system2_hops_per_session=cfg.get(
                "max_system2_hops_per_session", defaults.max_system2_hops_per_session
            ),
            max_cumulative_cost_usd_per_session=cfg.get(
                "max_cumulative_cost_usd_per_session", defaults.max_cumulative_cost_usd_per_session
            ),
            max_wall_clock_seconds_per_request=cfg.get(
                "max_wall_clock_seconds_per_request", defaults.max_wall_clock_seconds_per_request
            ),
        )


@dataclass
class SessionLoopState:
    system2_hops: int = 0
    cumulative_cost_usd: float = 0.0


class LoopGovernor:
    """Tracks and enforces per-session loop/cost budgets across requests."""

    def __init__(self, config: LoopGovernorConfig | None = None) -> None:
        self.config = config or LoopGovernorConfig()
        self._sessions: dict[str, SessionLoopState] = {}

    def session_state(self, session_id: str) -> SessionLoopState:
        return self._sessions.setdefault(session_id, SessionLoopState())

    def is_session_budget_exceeded(self, session_id: str) -> bool:
        """Return True if ``session_id`` has already exhausted its hop or cost budget.

        Called *before* escalating to System 2 for a new request; a breach
        does not raise, it signals the caller to fail safe to human review.
        """
        state = self.session_state(session_id)
        return (
            state.system2_hops >= self.config.max_system2_hops_per_session
            or state.cumulative_cost_usd >= self.config.max_cumulative_cost_usd_per_session
        )

    def is_wall_clock_exceeded(self, elapsed_seconds: float) -> bool:
        return elapsed_seconds >= self.config.max_wall_clock_seconds_per_request

    def record_hop(self, session_id: str, system: str, cost_usd: float) -> None:
        """Record one completed hop (a single provider call) against the session's budget."""
        state = self.session_state(session_id)
        if system == "system2":
            state.system2_hops += 1
        state.cumulative_cost_usd += cost_usd

    def reset_session(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)

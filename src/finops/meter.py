"""Per-request telemetry metering and monthly P&L aggregation.

Cross-reference: "From AI PoC to P&L Scale: Unit Economics, Fallback Math,
and Product Evaluation Gates"
(https://articles.namitsehgal.com/from-ai-poc-to-p-l-scale-unit-economics-fallback-math-and-product-evaluation-gates)

Mirrors the article's P&L table exactly:
  1. Gross Labor Capacity Freed = volume * minutes_saved_per_request * cost_per_agent_minute
  2. Realized Cash Savings       = Gross Labor Capacity Freed * realization_rate
  3. Incremental Contribution    = 0 for pure cost-efficiency use cases (override if you have one)
  4. Variable AI Spend           = volume * variable_cost_per_request
  5. Fixed AI Platform Spend     = fixed_monthly_platform_cost
  Net Monthly Benefit = Realized Cash Savings + Incremental Contribution - Variable - Fixed

Also tracks prompt-cache telemetry (``cache_creation_tokens``/``cache_read_tokens``,
mirroring Claude's ``cache_creation_input_tokens``/``cache_read_input_tokens`` usage
fields -- see https://platform.claude.com/docs/en/build-with-claude/extended-thinking)
so the cache hit rate -- one of the largest real-world cost levers most PoCs never
measure -- is visible in the FinOps numbers rather than silently absent.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

__all__ = ["MonthlyPnL", "RequestTelemetry", "UnitEconomicsMeter", "estimate_variable_cost_usd"]


@dataclass
class RequestTelemetry:
    request_id: str
    system: str  # "system1" | "system2"
    input_tokens: int
    output_tokens: int
    thinking_tokens: int
    latency_ms: float
    fallback_to_human: bool
    handling_minutes: float
    variable_cost_usd: float
    cache_creation_tokens: int = 0
    cache_read_tokens: int = 0


def estimate_variable_cost_usd(
    finops_config: Mapping[str, Any],
    *,
    system: str,
    input_tokens: int = 0,
    output_tokens: int = 0,
    cache_creation_tokens: int = 0,
    cache_read_tokens: int = 0,
) -> float:
    """Estimate the variable AI cost of one request.

    If ``finops_config["token_pricing"]`` is present, cost is computed from granular
    per-1K-token prices (``input_usd_per_1k`` / ``output_usd_per_1k`` /
    ``cache_write_usd_per_1k`` / ``cache_read_usd_per_1k``), matching how frontier
    providers actually bill -- cache reads at a steep discount versus fresh input
    tokens. ``output_tokens`` already includes any thinking/reasoning tokens (see
    ``src/providers/base.py``), so they are never double-counted here.

    Falls back to the flat ``variable_cost_per_request_usd`` when no granular
    pricing is configured, with System 1 billed at 10% of that flat rate to reflect
    its near-zero deterministic-rule cost (no model call is made on that path).
    """
    pricing = finops_config.get("token_pricing")
    if not pricing:
        flat = finops_config.get("variable_cost_per_request_usd", 0.0)
        return flat * 0.1 if system == "system1" else flat

    return (
        (input_tokens / 1000.0) * pricing.get("input_usd_per_1k", 0.0)
        + (output_tokens / 1000.0) * pricing.get("output_usd_per_1k", 0.0)
        + (cache_creation_tokens / 1000.0) * pricing.get("cache_write_usd_per_1k", 0.0)
        + (cache_read_tokens / 1000.0) * pricing.get("cache_read_usd_per_1k", 0.0)
    )


@dataclass
class MonthlyPnL:
    monthly_volume: int
    avg_handling_minutes: float
    minutes_saved_per_request: float
    gross_labor_capacity_freed_usd: float
    realized_cash_savings_usd: float
    incremental_contribution_usd: float
    variable_ai_spend_usd: float
    fixed_platform_spend_usd: float
    net_monthly_benefit_usd: float
    cumulative_benefit_by_payback_month_usd: float
    payback_target_usd: float
    meets_payback_target: bool

    def to_dict(self) -> dict[str, Any]:
        return {k: (round(v, 2) if isinstance(v, float) else v) for k, v in self.__dict__.items()}


class UnitEconomicsMeter:
    """Records per-request telemetry and aggregates it into a monthly P&L view."""

    def __init__(self, finops_config: dict[str, Any]) -> None:
        self.config = finops_config
        self._records: list[RequestTelemetry] = []

    def record(self, telemetry: RequestTelemetry) -> None:
        self._records.append(telemetry)

    def cache_hit_rate(self) -> float:
        """Share of cache-eligible input tokens served from cache rather than freshly billed.

        Mirrors Claude's ``cache_read_input_tokens / (cache_read_input_tokens +
        cache_creation_input_tokens)`` -- a near-zero rate usually means either no
        caching is configured, or something (changing thinking budget/effort, volatile
        context ordering) is invalidating the cache breakpoint on every request.
        """
        total = sum(r.cache_creation_tokens + r.cache_read_tokens for r in self._records)
        if total == 0:
            return 0.0
        return sum(r.cache_read_tokens for r in self._records) / total

    @property
    def records(self) -> list[RequestTelemetry]:
        return list(self._records)

    def fallback_rate(self) -> float:
        if not self._records:
            return 0.0
        return sum(1 for r in self._records if r.fallback_to_human) / len(self._records)

    def system1_coverage(self) -> float:
        if not self._records:
            return 0.0
        return sum(1 for r in self._records if r.system == "system1") / len(self._records)

    def avg_handling_minutes(self) -> float:
        if not self._records:
            return self.config.get("baseline_handling_minutes", 0.0)
        return sum(r.handling_minutes for r in self._records) / len(self._records)

    def avg_variable_cost_per_request(self) -> float:
        if not self._records:
            return self.config.get("variable_cost_per_request_usd", 0.0)
        return sum(r.variable_cost_usd for r in self._records) / len(self._records)

    def monthly_pnl(self, incremental_contribution_usd: float = 0.0) -> MonthlyPnL:
        cfg = self.config
        volume = cfg.get("monthly_volume", 0)
        baseline_minutes = cfg.get("baseline_handling_minutes", 8.0)

        avg_minutes = self.avg_handling_minutes()
        minutes_saved = max(0.0, baseline_minutes - avg_minutes)

        cost_per_minute = cfg.get("loaded_cost_per_agent_minute_usd", 0.0)
        gross_labor_capacity_freed = volume * minutes_saved * cost_per_minute

        realization_rate = cfg.get("realization_rate", 0.0)
        realized_cash_savings = gross_labor_capacity_freed * realization_rate

        variable_cost_per_request = self.avg_variable_cost_per_request()
        variable_ai_spend = volume * variable_cost_per_request
        fixed_platform_spend = cfg.get("fixed_monthly_platform_cost_usd", 0.0)

        net_monthly_benefit = (
            realized_cash_savings + incremental_contribution_usd - variable_ai_spend - fixed_platform_spend
        )

        payback_months = cfg.get("payback_months", 4)
        one_time_investment = cfg.get("one_time_investment_usd", 0.0)
        cumulative_benefit = net_monthly_benefit * payback_months
        payback_target = one_time_investment

        return MonthlyPnL(
            monthly_volume=volume,
            avg_handling_minutes=avg_minutes,
            minutes_saved_per_request=minutes_saved,
            gross_labor_capacity_freed_usd=gross_labor_capacity_freed,
            realized_cash_savings_usd=realized_cash_savings,
            incremental_contribution_usd=incremental_contribution_usd,
            variable_ai_spend_usd=variable_ai_spend,
            fixed_platform_spend_usd=fixed_platform_spend,
            net_monthly_benefit_usd=net_monthly_benefit,
            cumulative_benefit_by_payback_month_usd=cumulative_benefit,
            payback_target_usd=payback_target,
            meets_payback_target=cumulative_benefit >= payback_target,
        )

    def write_telemetry_log(self, path: str | Path) -> None:
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("w", encoding="utf-8") as fh:
            for record in self._records:
                fh.write(json.dumps(record.__dict__) + "\n")

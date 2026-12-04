from __future__ import annotations

from src.finops.meter import RequestTelemetry, UnitEconomicsMeter


def _telemetry(system="system1", fallback=False, handling_minutes=5.5, variable_cost=0.004):
    return RequestTelemetry(
        request_id="r1",
        system=system,
        input_tokens=10,
        output_tokens=20,
        thinking_tokens=5,
        latency_ms=100.0,
        fallback_to_human=fallback,
        handling_minutes=handling_minutes,
        variable_cost_usd=variable_cost,
    )


def test_fallback_rate_and_system1_coverage_with_no_records():
    meter = UnitEconomicsMeter({})
    assert meter.fallback_rate() == 0.0
    assert meter.system1_coverage() == 0.0


def test_fallback_rate_and_system1_coverage_computed_correctly():
    meter = UnitEconomicsMeter({})
    meter.record(_telemetry(system="system1", fallback=False))
    meter.record(_telemetry(system="system1", fallback=True))
    meter.record(_telemetry(system="system2", fallback=False))
    meter.record(_telemetry(system="system2", fallback=False))
    assert meter.fallback_rate() == 0.25
    assert meter.system1_coverage() == 0.5


def test_monthly_pnl_matches_hand_calculated_example():
    config = {
        "monthly_volume": 20000,
        "baseline_handling_minutes": 8.0,
        "loaded_cost_per_agent_minute_usd": 1.0,
        "realization_rate": 0.65,
        "variable_cost_per_request_usd": 0.04,
        "fixed_monthly_platform_cost_usd": 18000,
        "payback_months": 4,
        "one_time_investment_usd": 600000,
    }
    meter = UnitEconomicsMeter(config)
    meter.record(_telemetry(handling_minutes=5.5, variable_cost=0.04))

    pnl = meter.monthly_pnl()

    # minutes_saved = 8.0 - 5.5 = 2.5; gross = 20000 * 2.5 * 1.0 = 50000
    assert pnl.minutes_saved_per_request == 2.5
    assert pnl.gross_labor_capacity_freed_usd == 50000.0
    # realized = 50000 * 0.65 = 32500
    assert pnl.realized_cash_savings_usd == 32500.0
    # variable_ai_spend = 20000 * 0.04 = 800; net = 32500 + 0 - 800 - 18000 = 13700
    assert pnl.variable_ai_spend_usd == 800.0
    assert pnl.net_monthly_benefit_usd == 13700.0
    assert pnl.cumulative_benefit_by_payback_month_usd == 13700.0 * 4
    assert pnl.meets_payback_target is False  # 54800 < 600000


def test_monthly_pnl_with_no_records_falls_back_to_config_baseline():
    config = {
        "monthly_volume": 1000,
        "baseline_handling_minutes": 8.0,
        "variable_cost_per_request_usd": 0.05,
    }
    meter = UnitEconomicsMeter(config)
    pnl = meter.monthly_pnl()
    assert pnl.avg_handling_minutes == 8.0
    assert pnl.minutes_saved_per_request == 0.0


def test_write_telemetry_log_creates_jsonl_file(tmp_path):
    meter = UnitEconomicsMeter({})
    meter.record(_telemetry())
    out_path = tmp_path / "telemetry.jsonl"
    meter.write_telemetry_log(out_path)
    lines = out_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    assert "r1" in lines[0]

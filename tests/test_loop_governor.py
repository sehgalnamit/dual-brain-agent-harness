from __future__ import annotations

from src.harness.loop_governor import LoopGovernor, LoopGovernorConfig


def test_from_domain_config_uses_defaults_when_section_missing():
    config = LoopGovernorConfig.from_domain_config({})
    defaults = LoopGovernorConfig()
    assert config == defaults


def test_from_domain_config_reads_overrides():
    config = LoopGovernorConfig.from_domain_config(
        {"harness": {"loop_governor": {"max_system2_hops_per_session": 5}}}
    )
    assert config.max_system2_hops_per_session == 5
    assert config.max_cumulative_cost_usd_per_session == LoopGovernorConfig().max_cumulative_cost_usd_per_session


def test_session_budget_not_exceeded_initially():
    governor = LoopGovernor(LoopGovernorConfig(max_system2_hops_per_session=3))
    assert governor.is_session_budget_exceeded("s1") is False


def test_session_budget_exceeded_after_enough_hops():
    governor = LoopGovernor(LoopGovernorConfig(max_system2_hops_per_session=2))
    governor.record_hop("s1", "system2", 0.01)
    assert governor.is_session_budget_exceeded("s1") is False
    governor.record_hop("s1", "system2", 0.01)
    assert governor.is_session_budget_exceeded("s1") is True


def test_system1_hops_do_not_count_toward_hop_budget():
    governor = LoopGovernor(LoopGovernorConfig(max_system2_hops_per_session=1))
    governor.record_hop("s1", "system1", 0.0)
    governor.record_hop("s1", "system1", 0.0)
    assert governor.session_state("s1").system2_hops == 0
    assert governor.is_session_budget_exceeded("s1") is False


def test_session_budget_exceeded_after_cumulative_cost():
    governor = LoopGovernor(LoopGovernorConfig(max_cumulative_cost_usd_per_session=1.0))
    governor.record_hop("s1", "system2", 0.6)
    assert governor.is_session_budget_exceeded("s1") is False
    governor.record_hop("s1", "system2", 0.6)
    assert governor.is_session_budget_exceeded("s1") is True


def test_sessions_are_tracked_independently():
    governor = LoopGovernor(LoopGovernorConfig(max_system2_hops_per_session=1))
    governor.record_hop("s1", "system2", 0.0)
    assert governor.is_session_budget_exceeded("s1") is True
    assert governor.is_session_budget_exceeded("s2") is False


def test_reset_session_clears_state():
    governor = LoopGovernor(LoopGovernorConfig(max_system2_hops_per_session=1))
    governor.record_hop("s1", "system2", 0.0)
    assert governor.is_session_budget_exceeded("s1") is True
    governor.reset_session("s1")
    assert governor.is_session_budget_exceeded("s1") is False


def test_wall_clock_exceeded():
    governor = LoopGovernor(LoopGovernorConfig(max_wall_clock_seconds_per_request=5.0))
    assert governor.is_wall_clock_exceeded(2.0) is False
    assert governor.is_wall_clock_exceeded(5.0) is True
    assert governor.is_wall_clock_exceeded(10.0) is True

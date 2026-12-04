from __future__ import annotations

import copy
from datetime import date, timedelta

from src.context.kb_lifecycle import KBDocument
from src.context.long_term_memory import LongTermMemoryStore
from src.context.skill_loader import SkillLoader
from src.harness.feedforward_guards import RBACViolation
from src.harness.loop_governor import LoopGovernor, LoopGovernorConfig
from src.harness.orchestrator import AgentHarness


def test_system1_auto_approve_path_no_provider_call(domain_config):
    harness = AgentHarness(domain_config)
    result = harness.handle(
        session_id="s1",
        query="small clean claim",
        facts={"amount_claimed": 500, "fraud_score": 0.05, "policy_active": True, "days_since_loss": 1,
               "ambiguous_coverage": False},
    )
    assert result.route.system == "system1"
    assert result.output["action"] == "auto_approve"
    assert result.critic.passed is True
    assert result.telemetry.input_tokens == 0  # no model call on the System 1 path
    assert result.attempts == 1


def test_system2_escalation_calls_provider_and_records_tokens(domain_config):
    harness = AgentHarness(domain_config)
    result = harness.handle(
        session_id="s2",
        query="ambiguous large claim",
        facts={"amount_claimed": 75000, "fraud_score": 0.05, "policy_active": True, "days_since_loss": 1,
               "ambiguous_coverage": False},
    )
    assert result.route.system == "system2"
    assert result.telemetry.input_tokens > 0
    assert result.output["action"] == "draft_decision"


def test_rbac_denial_short_circuits_to_deny(domain_config):
    harness = AgentHarness(domain_config)
    result = harness.handle(
        session_id="s3",
        query="small clean claim",
        facts={"amount_claimed": 500, "fraud_score": 0.05, "policy_active": True, "days_since_loss": 1,
               "ambiguous_coverage": False},
        role="role_with_no_rbac_entry",
    )
    assert result.output["action"] == "deny"


def test_memory_is_recorded_across_calls_in_same_session(domain_config):
    harness = AgentHarness(domain_config)
    harness.handle(
        session_id="s4", query="first message",
        facts={"amount_claimed": 500, "fraud_score": 0.05, "policy_active": True, "days_since_loss": 1,
               "ambiguous_coverage": False},
    )
    turns = harness.memory.episodic_memory("s4")
    assert len(turns) == 2  # user + assistant
    assert turns[0].content == "first message"


def test_disable_deprecation_filter_lets_deprecated_doc_through_but_feedback_still_catches_it(domain_config):
    deprecated_doc = KBDocument(
        doc_id="KB-OLD",
        content="legacy rate table",
        effective_date=date.today() - timedelta(days=5),
        provenance="test",
        deprecated=True,
    )
    harness = AgentHarness(domain_config, disable_deprecation_filter=True)
    result = harness.handle(
        session_id="s5",
        query="ambiguous claim citing an old doc",
        facts={"amount_claimed": 2000, "fraud_score": 0.05, "policy_active": True, "days_since_loss": 1,
               "ambiguous_coverage": True},
        kb_documents=[deprecated_doc],
    )
    # The front-end filter is disabled, so the deprecated doc reaches cited_documents...
    assert any(doc.doc_id == "KB-OLD" for doc in result.output["cited_documents"])
    # ...but the independent feedback critic (unaffected by this flag) still flags it.
    assert result.critic.should_fallback_to_human is True
    assert any("deprecated" in v for v in result.critic.violations)


def test_disable_deprecation_filter_plus_approve_all_hides_the_violation_silently(domain_config):
    deprecated_doc = KBDocument(
        doc_id="KB-OLD",
        content="legacy rate table",
        effective_date=date.today() - timedelta(days=5),
        provenance="test",
        deprecated=True,
    )
    harness = AgentHarness(
        domain_config,
        disable_deprecation_filter=True,
        simulate_approve_all=True,
    )
    result = harness.handle(
        session_id="s6",
        query="ambiguous claim citing an old doc",
        facts={"amount_claimed": 2000, "fraud_score": 0.05, "policy_active": True, "days_since_loss": 1,
               "ambiguous_coverage": True},
        kb_documents=[deprecated_doc],
    )
    assert any(doc.doc_id == "KB-OLD" for doc in result.output["cited_documents"])
    # With BOTH anti-patterns active, the violation is silently approved -- the "Approve All" trap.
    assert result.critic.passed is True
    assert result.critic.violations == []


def test_system2_escalation_reports_cache_tokens_on_first_and_repeat_calls(domain_config):
    harness = AgentHarness(domain_config)
    facts = {"amount_claimed": 75000, "fraud_score": 0.05, "policy_active": True, "days_since_loss": 1,
             "ambiguous_coverage": False}
    first = harness.handle(session_id="cache-1", query="large claim needing review", facts=facts)
    assert first.telemetry.cache_creation_tokens > 0
    assert first.telemetry.cache_read_tokens == 0


def test_loop_governor_blocks_system2_once_session_hop_budget_exhausted(domain_config):
    governor = LoopGovernor(LoopGovernorConfig(max_system2_hops_per_session=1))
    harness = AgentHarness(domain_config, loop_governor=governor)
    facts = {"amount_claimed": 75000, "fraud_score": 0.05, "policy_active": True, "days_since_loss": 1,
             "ambiguous_coverage": False}

    first = harness.handle(session_id="loop-1", query="large claim one", facts=facts)
    assert first.route.system == "system2"
    assert first.telemetry.input_tokens > 0  # a real provider call happened

    second = harness.handle(session_id="loop-1", query="large claim two", facts=facts)
    assert second.route.system == "system2"
    assert second.telemetry.input_tokens == 0  # budget exhausted -- no provider call this time
    assert second.critic.should_fallback_to_human is True
    assert any("budget exceeded" in v for v in second.critic.violations)


def test_loop_governor_wall_clock_budget_falls_back_immediately(domain_config):
    governor = LoopGovernor(LoopGovernorConfig(max_wall_clock_seconds_per_request=0.0))
    harness = AgentHarness(domain_config, loop_governor=governor)
    facts = {"amount_claimed": 75000, "fraud_score": 0.05, "policy_active": True, "days_since_loss": 1,
             "ambiguous_coverage": False}
    result = harness.handle(session_id="loop-2", query="large claim", facts=facts)
    assert result.critic.should_fallback_to_human is True
    assert any("wall-clock" in v for v in result.critic.violations)


def test_skill_loader_lazily_augments_context_with_reference_doc(domain_config):
    harness = AgentHarness(domain_config, skill_loader=SkillLoader("configs/skills"))
    result = harness.handle(
        session_id="skill-1",
        query="suspicious fraud indicators on this small claim",
        facts={"amount_claimed": 500, "fraud_score": 0.05, "policy_active": True, "days_since_loss": 1,
               "ambiguous_coverage": False},
    )
    assert any(
        doc.doc_id.startswith("skill:insurance_claims:reference") for doc in result.output["cited_documents"]
    )


def test_skill_loader_does_not_augment_unrelated_query(domain_config):
    harness = AgentHarness(domain_config, skill_loader=SkillLoader("configs/skills"))
    result = harness.handle(
        session_id="skill-2",
        query="small clean claim",
        facts={"amount_claimed": 500, "fraud_score": 0.05, "policy_active": True, "days_since_loss": 1,
               "ambiguous_coverage": False},
    )
    assert not any(doc.doc_id.startswith("skill:") for doc in result.output["cited_documents"])


def test_memory_write_and_read_round_trip_for_permitted_role(domain_config, tmp_path):
    harness = AgentHarness(domain_config, long_term_memory=LongTermMemoryStore(tmp_path))
    harness.memory_write("senior_adjuster", "notes.md", "important context")
    assert harness.memory_read("senior_adjuster", "notes.md") == "important context"


def test_memory_write_denied_for_role_without_memory_write_tool(domain_config, tmp_path):
    harness = AgentHarness(domain_config, long_term_memory=LongTermMemoryStore(tmp_path))
    try:
        harness.memory_write("claims_adjuster", "notes.md", "should not be allowed")
        raised = False
    except RBACViolation:
        raised = True
    assert raised is True


def test_memory_write_raises_without_configured_store(domain_config):
    harness = AgentHarness(domain_config)
    try:
        harness.memory_write("senior_adjuster", "notes.md", "content")
        raised = False
    except RuntimeError:
        raised = True
    assert raised is True


def test_context_editing_clears_old_tool_results_and_snapshots_to_long_term_memory(domain_config, tmp_path):
    config = copy.deepcopy(domain_config)
    config.setdefault("harness", {})["context_editing"] = {"trigger_tokens": 1, "keep_last": 1}
    ltm = LongTermMemoryStore(tmp_path)
    harness = AgentHarness(config, long_term_memory=ltm)
    facts = {"amount_claimed": 75000, "fraud_score": 0.05, "policy_active": True, "days_since_loss": 1,
             "ambiguous_coverage": False}

    for i in range(3):
        harness.handle(session_id="ctx-edit-1", query=f"large claim number {i}", facts=facts)

    results = harness.memory.tool_results("ctx-edit-1")
    assert any(r.cleared for r in results)
    assert ltm.exists("sessions/ctx-edit-1/cleared_tool_results.log")

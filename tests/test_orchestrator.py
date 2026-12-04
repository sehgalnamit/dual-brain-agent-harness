from __future__ import annotations

from datetime import date, timedelta

from src.context.kb_lifecycle import KBDocument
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

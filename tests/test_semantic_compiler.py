from __future__ import annotations

from src.context.kb_lifecycle import KBDocument
from src.context.semantic_compiler import ContextBudget, SemanticCompiler, estimate_tokens


def test_estimate_tokens_is_deterministic_and_monotonic():
    short = estimate_tokens("hello")
    long = estimate_tokens("hello " * 100)
    assert short < long
    assert estimate_tokens("hello") == estimate_tokens("hello")


def test_progressive_disclosure_expands_fields_only_when_object_mentioned(domain_config):
    compiler = SemanticCompiler(domain_config)
    context = compiler.compile(query="Tell me about this Claim", working_memory="")
    assert "Claim (fields:" in context.ontology_section
    # Policy is not mentioned in the query -> name only, no field expansion.
    assert "Policy (fields:" not in context.ontology_section
    assert "- Policy" in context.ontology_section


def test_compile_respects_token_budget_and_flags_truncation(domain_config):
    tiny_budget = ContextBudget(max_tokens=200, ontology_tokens=5, policy_tokens=5, memory_tokens=5, kb_tokens=5)
    compiler = SemanticCompiler(domain_config, budget=tiny_budget)
    long_memory = "word " * 500
    context = compiler.compile(query="Claim Policy Claimant", working_memory=long_memory)
    assert "memory" in context.truncated_sections
    assert estimate_tokens(context.memory_section) <= tiny_budget.memory_tokens + 5  # small truncation slack


def test_compile_kb_documents_includes_citations_and_truncates_by_budget(domain_config):
    docs = [
        KBDocument(
            doc_id=f"DOC-{i}",
            content="x" * 600,
            effective_date=__import__("datetime").date.today(),
            provenance="test",
        )
        for i in range(5)
    ]
    compiler = SemanticCompiler(domain_config, budget=ContextBudget(kb_tokens=500))
    context = compiler.compile(query="irrelevant", working_memory="", kb_documents=docs)
    assert "kb" in context.truncated_sections
    assert len(context.kb_citations) < len(docs)
    assert context.kb_citations[0] == "DOC-0"


def test_as_prompt_block_includes_all_sections(domain_config):
    compiler = SemanticCompiler(domain_config)
    context = compiler.compile(query="Claim", working_memory="prior turn")
    rendered = context.as_prompt_block()
    assert "## Ontology" in rendered
    assert "## Active Policy" in rendered
    assert "## Working Memory" in rendered
    assert "## Knowledge Base" in rendered

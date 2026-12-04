"""Progressive-disclosure context compiler (Context Engineering layer).

Cross-reference: "Bridging Systems and Intelligence: Ontologies, Semantic
Layers, Data Products, and UDP 2.0 in BFSI"
(https://articles.namitsehgal.com/bridging-systems-and-intelligence-ontologies-semantic-layers-data-products-and-udp-2-0-in-bfsi)

Instead of dumping raw ontology documents, full session transcripts, and
every retrieved KB chunk into the prompt, the compiler progressively
discloses only what's relevant to the current query, under a strict token
budget:

1. Ontology summary  -- object names only, expanded to fields/business rules
   only for objects whose name is mentioned in the query.
2. Active policy      -- the subset of System 1 rules / RBAC roles relevant
   to the request.
3. Pruned working memory -- compacted session state (see memory_manager.py).
4. KB snippets        -- already filtered for deprecation/effective-date by
   kb_lifecycle.py; truncated to fit the remaining budget.

A plain ``len(text) // 4`` heuristic stands in for a real tokenizer so the
module has zero network/model dependencies and is fully unit-testable
offline.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from src.context.kb_lifecycle import KBDocument

__all__ = ["CompiledContext", "ContextBudget", "SemanticCompiler", "estimate_tokens"]


def estimate_tokens(text: str) -> int:
    """Cheap, deterministic token estimate (~4 chars/token) with no model dependency."""
    return max(1, len(text) // 4)


@dataclass
class ContextBudget:
    """Token budget allocated to each progressively-disclosed context section."""

    max_tokens: int = 4000
    ontology_tokens: int = 800
    policy_tokens: int = 600
    memory_tokens: int = 1200
    kb_tokens: int = 1400


@dataclass
class CompiledContext:
    ontology_section: str
    policy_section: str
    memory_section: str
    kb_section: str
    kb_citations: list[str] = field(default_factory=list)
    truncated_sections: list[str] = field(default_factory=list)

    @property
    def total_tokens(self) -> int:
        return sum(
            estimate_tokens(section)
            for section in (self.ontology_section, self.policy_section, self.memory_section, self.kb_section)
        )

    def as_prompt_block(self) -> str:
        """Render the compiled context as a single prompt-ready text block."""
        parts = [
            "## Ontology\n" + self.ontology_section,
            "## Active Policy\n" + self.policy_section,
            "## Working Memory\n" + self.memory_section,
            "## Knowledge Base\n" + self.kb_section,
        ]
        return "\n\n".join(p for p in parts if p.strip())


class SemanticCompiler:
    """Compiles a budgeted, progressively-disclosed context block for a request."""

    def __init__(self, domain_config: dict[str, Any], budget: ContextBudget | None = None) -> None:
        self.domain_config = domain_config
        self.budget = budget or ContextBudget()

    def compile(
        self,
        query: str,
        working_memory: str,
        kb_documents: Sequence[KBDocument] = (),
    ) -> CompiledContext:
        truncated: list[str] = []

        ontology_section = self._compile_ontology(query)
        ontology_section, was_truncated = _truncate(ontology_section, self.budget.ontology_tokens)
        if was_truncated:
            truncated.append("ontology")

        policy_section = self._compile_policy(query)
        policy_section, was_truncated = _truncate(policy_section, self.budget.policy_tokens)
        if was_truncated:
            truncated.append("policy")

        memory_section, was_truncated = _truncate(working_memory, self.budget.memory_tokens)
        if was_truncated:
            truncated.append("memory")

        kb_section, citations, was_truncated = self._compile_kb(kb_documents)
        if was_truncated:
            truncated.append("kb")

        return CompiledContext(
            ontology_section=ontology_section,
            policy_section=policy_section,
            memory_section=memory_section,
            kb_section=kb_section,
            kb_citations=citations,
            truncated_sections=truncated,
        )

    def _compile_ontology(self, query: str) -> str:
        ontology = self.domain_config.get("ontology", {})
        objects = ontology.get("objects", [])
        query_lower = query.lower()
        lines: list[str] = []
        for obj in objects:
            name = obj.get("name", "")
            mentioned = name.lower() in query_lower
            if mentioned:
                fields = ", ".join(obj.get("fields", []))
                lines.append(f"- {name} (fields: {fields})")
            else:
                # Progressive disclosure: name only, no field expansion, when not relevant.
                lines.append(f"- {name}")
        for rel in ontology.get("relationships", []):
            lines.append(f"  relationship: {rel}")
        relevant_rules = [
            rule for rule in ontology.get("business_rules", []) if _rule_is_relevant(rule, query_lower, objects)
        ]
        for rule in relevant_rules:
            lines.append(f"  rule[{rule.get('id')}]: {rule.get('description')}")
        return "\n".join(lines)

    def _compile_policy(self, query: str) -> str:
        policy = self.domain_config.get("policy", {})
        lines: list[str] = []
        deprecation = policy.get("deprecation", {})
        if deprecation.get("enforce"):
            lines.append(
                f"Deprecation filter: ENFORCED (max_document_age_days="
                f"{deprecation.get('max_document_age_days')})"
            )
        roles = policy.get("rbac", {}).get("roles", [])
        for role in roles:
            lines.append(f"Role {role.get('name')}: allowed_tools={role.get('allowed_tools')}")
        return "\n".join(lines)

    def _compile_kb(self, kb_documents: Sequence[KBDocument]) -> tuple[str, list[str], bool]:
        lines: list[str] = []
        citations: list[str] = []
        used_tokens = 0
        truncated = False
        for doc in kb_documents:
            snippet = f"[{doc.doc_id}] ({doc.effective_date}): {doc.content}"
            snippet_tokens = estimate_tokens(snippet)
            if used_tokens + snippet_tokens > self.budget.kb_tokens:
                truncated = True
                break
            lines.append(snippet)
            citations.append(doc.doc_id)
            used_tokens += snippet_tokens
        return "\n".join(lines), citations, truncated


def _rule_is_relevant(rule: dict[str, Any], query_lower: str, objects: Sequence[dict[str, Any]]) -> bool:
    description = rule.get("description", "").lower()
    for obj in objects:
        name = obj.get("name", "").lower()
        if name and name in query_lower and name in description:
            return True
    return False


def _truncate(text: str, token_budget: int) -> tuple[str, bool]:
    if estimate_tokens(text) <= token_budget:
        return text, False
    char_budget = token_budget * 4
    return text[:char_budget].rstrip() + " …[truncated]", True

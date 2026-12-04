"""Episodic vs. working memory compaction and session-state persistence.

Episodic memory is the full, append-only transcript of a session. Working
memory is a bounded, relevance-scored compaction of it -- what actually gets
packed into the prompt. Keeping the two separate is what prevents "context
rot": as a session grows, raw transcript length keeps climbing but the
*compiled* working memory stays inside its token budget because low-value
turns are dropped first.

``apply_context_editing`` additionally tracks and clears *tool-call
results* independently of chat turns, mirroring Claude's
``clear_tool_uses_20250919`` context-editing strategy (see
https://platform.claude.com/docs/en/build-with-claude/context-editing):
once accumulated tool-result tokens cross a configured trigger, older
results are cleared, keeping only the most recent ``keep_last``. Pair this
with ``src/context/long_term_memory.py`` to snapshot anything important
before it is cleared.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from src.context.semantic_compiler import estimate_tokens

__all__ = ["InMemoryStateStore", "MemoryManager", "StateStore", "ToolResult", "Turn"]


@dataclass
class Turn:
    role: str  # "user" | "assistant" | "system"
    content: str
    turn_index: int


@dataclass
class ToolResult:
    tool_name: str
    content: str
    turn_index: int
    cleared: bool = False


class StateStore(Protocol):
    """Pluggable session-state backend (in-memory by default; swap for Redis/DB in prod)."""

    def load(self, session_id: str) -> list[Turn]: ...

    def save(self, session_id: str, turns: list[Turn]) -> None: ...


class InMemoryStateStore:
    """Default, dependency-free session store. Not shared across processes."""

    def __init__(self) -> None:
        self._sessions: dict[str, list[Turn]] = {}

    def load(self, session_id: str) -> list[Turn]:
        return list(self._sessions.get(session_id, []))

    def save(self, session_id: str, turns: list[Turn]) -> None:
        self._sessions[session_id] = list(turns)


@dataclass
class MemoryManager:
    """Appends to episodic memory and compacts a bounded working-memory summary.

    Compaction scoring is deliberately simple and explainable (recency +
    keyword overlap with the current query) rather than another LLM call --
    keeping the harness's own memory management inside the deterministic
    System 1 path.
    """

    store: StateStore = field(default_factory=InMemoryStateStore)
    working_memory_token_budget: int = 1200
    recency_half_life_turns: float = 6.0
    _tool_results: dict[str, list[ToolResult]] = field(default_factory=dict, repr=False)

    def append(self, session_id: str, role: str, content: str) -> None:
        turns = self.store.load(session_id)
        turns.append(Turn(role=role, content=content, turn_index=len(turns)))
        self.store.save(session_id, turns)

    def episodic_memory(self, session_id: str) -> list[Turn]:
        return self.store.load(session_id)

    def compact(self, session_id: str, query: str = "") -> str:
        """Return a bounded working-memory string for ``session_id``.

        Turns are scored by recency (more recent = higher) and keyword
        overlap with ``query``, then greedily included newest/highest-scoring
        first until the token budget is exhausted.
        """
        turns = self.store.load(session_id)
        if not turns:
            return ""

        latest_index = turns[-1].turn_index
        query_terms = {w.lower() for w in query.split() if len(w) > 2}

        scored = []
        for turn in turns:
            age = latest_index - turn.turn_index
            recency_score = 0.5 ** (age / self.recency_half_life_turns)
            overlap = len(query_terms & {w.lower() for w in turn.content.split()})
            scored.append((recency_score + overlap, turn))

        scored.sort(key=lambda pair: pair[0], reverse=True)

        included: list[Turn] = []
        used_tokens = 0
        for _, turn in scored:
            line = f"[{turn.role}] {turn.content}"
            tokens = estimate_tokens(line)
            if used_tokens + tokens > self.working_memory_token_budget:
                continue
            included.append(turn)
            used_tokens += tokens

        included.sort(key=lambda t: t.turn_index)
        return "\n".join(f"[{t.role}] {t.content}" for t in included)

    def record_tool_result(self, session_id: str, tool_name: str, content: str) -> None:
        """Track a tool-call result separately from chat turns, for context editing."""
        results = self._tool_results.setdefault(session_id, [])
        results.append(ToolResult(tool_name=tool_name, content=content, turn_index=len(results)))

    def tool_results(self, session_id: str, *, include_cleared: bool = True) -> list[ToolResult]:
        results = self._tool_results.get(session_id, [])
        if include_cleared:
            return list(results)
        return [r for r in results if not r.cleared]

    def apply_context_editing(self, session_id: str, trigger_tokens: int, keep_last: int) -> list[ToolResult]:
        """Clear older, already-cleared-eligible tool results once accumulated tokens exceed
        ``trigger_tokens``, keeping only the most recent ``keep_last`` uncleared.

        Mirrors Claude's ``clear_tool_uses_20250919`` strategy. Returns the list of
        ``ToolResult``s newly cleared by this call (empty if the trigger wasn't hit),
        so the caller can snapshot their content into long-term memory before they're
        dropped from working context.
        """
        results = self._tool_results.get(session_id, [])
        uncleared = [r for r in results if not r.cleared]
        total_tokens = sum(estimate_tokens(r.content) for r in uncleared)
        if total_tokens <= trigger_tokens or len(uncleared) <= keep_last:
            return []

        to_clear = uncleared[:-keep_last] if keep_last > 0 else uncleared
        for result in to_clear:
            result.cleared = True
        return to_clear


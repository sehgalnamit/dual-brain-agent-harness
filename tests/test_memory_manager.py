from __future__ import annotations

from src.context.memory_manager import InMemoryStateStore, MemoryManager


def test_append_and_episodic_memory_round_trip():
    manager = MemoryManager(store=InMemoryStateStore())
    manager.append("s1", "user", "hello")
    manager.append("s1", "assistant", "hi there")
    turns = manager.episodic_memory("s1")
    assert [t.content for t in turns] == ["hello", "hi there"]
    assert [t.turn_index for t in turns] == [0, 1]


def test_compact_returns_empty_string_for_unknown_session():
    manager = MemoryManager(store=InMemoryStateStore())
    assert manager.compact("unknown-session") == ""


def test_compact_prioritizes_recent_and_query_relevant_turns():
    manager = MemoryManager(store=InMemoryStateStore(), working_memory_token_budget=10_000)
    for i in range(20):
        manager.append("s1", "user", f"turn about weather number {i}")
    manager.append("s1", "user", "a very specific claim amount discussion")

    compacted = manager.compact("s1", query="claim amount")
    assert "a very specific claim amount discussion" in compacted


def test_compact_respects_token_budget():
    manager = MemoryManager(store=InMemoryStateStore(), working_memory_token_budget=20)
    for i in range(50):
        manager.append("s1", "user", f"this is a reasonably long turn number {i} with filler words")

    compacted = manager.compact("s1", query="")
    from src.context.semantic_compiler import estimate_tokens

    assert estimate_tokens(compacted) <= 20


def test_compact_preserves_chronological_order_of_included_turns():
    manager = MemoryManager(store=InMemoryStateStore(), working_memory_token_budget=10_000)
    manager.append("s1", "user", "first")
    manager.append("s1", "assistant", "second")
    manager.append("s1", "user", "third")

    compacted = manager.compact("s1", query="")
    assert compacted.index("first") < compacted.index("second") < compacted.index("third")

from __future__ import annotations

import time

import pytest

from src.harness.workflow_patterns import orchestrator_workers, parallel_fanout, prompt_chain


def test_prompt_chain_runs_all_steps_in_order():
    result = prompt_chain(1, [lambda x: x + 1, lambda x: x * 2, lambda x: x - 3])
    assert result.value == ((1 + 1) * 2) - 3
    assert result.gate_failed is False
    assert result.stopped_at_step == 2


def test_prompt_chain_stops_early_when_gate_fails():
    calls = []

    def step(x):
        calls.append(x)
        return x + 1

    result = prompt_chain(0, [step, step, step], gate=lambda x: x < 2)
    assert result.gate_failed is True
    assert result.stopped_at_step == 1
    assert calls == [0, 1]  # third step never ran


def test_prompt_chain_with_no_steps_returns_initial_value():
    result = prompt_chain("start", [])
    assert result.value == "start"
    assert result.gate_failed is False


def test_parallel_fanout_preserves_order_and_runs_all_tasks():
    results = parallel_fanout([lambda: 1, lambda: 2, lambda: 3])
    assert results == [1, 2, 3]


def test_parallel_fanout_runs_concurrently_faster_than_sequential():
    def slow_task():
        time.sleep(0.2)
        return "done"

    start = time.perf_counter()
    results = parallel_fanout([slow_task, slow_task, slow_task], max_workers=3)
    elapsed = time.perf_counter() - start

    assert results == ["done", "done", "done"]
    assert elapsed < 0.5  # well under 3 * 0.2s if truly concurrent


def test_parallel_fanout_empty_tasks_returns_empty_list():
    assert parallel_fanout([]) == []


def test_orchestrator_workers_delegates_and_synthesizes():
    result = orchestrator_workers(
        ["a", "b", "c"],
        worker_fn=lambda s: s.upper(),
        synthesizer_fn=lambda results: "".join(results),
    )
    assert result == "ABC"


def test_orchestrator_workers_enforces_max_subtasks_cap():
    with pytest.raises(ValueError, match="exceeds the max_subtasks cap"):
        orchestrator_workers(
            ["a", "b", "c"],
            worker_fn=lambda s: s,
            synthesizer_fn=lambda results: results,
            max_subtasks=2,
        )


def test_orchestrator_workers_calls_on_subtask_hook_for_each_delegation():
    seen = []
    orchestrator_workers(
        ["a", "b"],
        worker_fn=lambda s: s,
        synthesizer_fn=lambda results: results,
        on_subtask=seen.append,
    )
    assert seen == ["a", "b"]

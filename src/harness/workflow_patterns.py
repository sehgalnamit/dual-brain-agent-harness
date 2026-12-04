"""Composable primitives for Anthropic's five canonical agent-workflow patterns.

See "Building Effective Agents" (https://www.anthropic.com/research/building-effective-agents)
and "Common workflow patterns for AI agents"
(https://claude.com/resources/articles/common-workflow-patterns-for-ai-agents-and-when-to-use-them).
Two of the five patterns already exist elsewhere in this repo under
different names -- this module names them explicitly and supplies the three
that don't yet have a home:

| Pattern              | Where it lives                                            |
|-----------------------|------------------------------------------------------------|
| Routing               | ``src/harness/router.py`` (``DualBrainRouter``)             |
| Evaluator-optimizer    | ``src/harness/feedback_sensors.py`` (retry loop)             |
| Prompt chaining        | ``prompt_chain`` below                                       |
| Parallelization        | ``parallel_fanout`` below                                    |
| Orchestrator-workers    | ``orchestrator_workers`` below                               |

These are intentionally generic (no LLM/provider dependency) so they are
unit-testable in isolation and reusable for any step function, not just
System 2 calls.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Generic, TypeVar

__all__ = ["ChainStepResult", "orchestrator_workers", "parallel_fanout", "prompt_chain"]

T = TypeVar("T")
R = TypeVar("R")


@dataclass
class ChainStepResult(Generic[T]):
    value: T
    stopped_at_step: int
    gate_failed: bool


def prompt_chain(
    initial_value: T,
    steps: Sequence[Callable[[T], T]],
    gate: Callable[[T], bool] | None = None,
) -> ChainStepResult[T]:
    """Sequentially apply ``steps``, each processing the previous step's output.

    If ``gate`` is given, it is checked after every step; the chain stops
    early (without running remaining steps) the first time ``gate`` returns
    ``False``. This is the "prompt chaining" pattern: decomposing a task into
    a fixed sequence with optional programmatic checks between steps.
    """
    value = initial_value
    for index, step in enumerate(steps):
        value = step(value)
        if gate is not None and not gate(value):
            return ChainStepResult(value=value, stopped_at_step=index, gate_failed=True)
    return ChainStepResult(value=value, stopped_at_step=len(steps) - 1, gate_failed=False)


def parallel_fanout(tasks: Sequence[Callable[[], R]], max_workers: int = 4) -> list[R]:
    """Run independent ``tasks`` concurrently and return results in the original order.

    This is the "parallelization" pattern (sectioning): splitting a task into
    independent subtasks run simultaneously, then merging results. Use this
    when sub-questions are genuinely independent and latency, not sequencing,
    is the bottleneck.
    """
    if not tasks:
        return []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [executor.submit(task) for task in tasks]
        return [future.result() for future in futures]


def orchestrator_workers(
    subtasks: Sequence[str],
    worker_fn: Callable[[str], R],
    synthesizer_fn: Callable[[list[R]], R],
    *,
    max_subtasks: int = 10,
    on_subtask: Callable[[str], None] | None = None,
) -> R:
    """Delegate each of ``subtasks`` to ``worker_fn`` and merge results with ``synthesizer_fn``.

    This is the "orchestrator-workers" pattern: a central call breaks a task
    into pieces, delegates them, and synthesizes the results. ``max_subtasks``
    is a hard, non-negotiable cap -- unlike a model dynamically deciding how
    many subtasks to spawn, this harness never lets delegation grow
    unbounded. Pass ``on_subtask`` to hook each delegation into
    ``src/harness/loop_governor.py`` (e.g. ``on_subtask=lambda _: governor.record_hop(...)``)
    so recursive delegation is still bounded by the session's overall budget.

    Raises:
        ValueError: if ``len(subtasks) > max_subtasks``.
    """
    if len(subtasks) > max_subtasks:
        raise ValueError(
            f"{len(subtasks)} subtasks exceeds the max_subtasks cap of {max_subtasks} -- "
            "split into multiple orchestrator_workers calls or raise the cap deliberately."
        )

    results: list[R] = []
    for subtask in subtasks:
        results.append(worker_fn(subtask))
        if on_subtask is not None:
            on_subtask(subtask)
    return synthesizer_fn(results)

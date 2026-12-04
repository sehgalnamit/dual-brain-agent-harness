# AGENTS.md — Architectural Invariants & Module Map

This file is the concise map an engineer (human or AI coding agent) should
read before touching this repository. It states what must never change
without a deliberate, reviewed decision.

## 1. The three layers, one request

Every request flows through exactly these layers, in this order, regardless
of domain:

```
compile (context) -> route (harness) -> guard (harness) -> execute (provider) -> verify (harness) -> meter (finops)
```

| Layer | Module | Responsibility |
|---|---|---|
| Context Engineering | [src/context/semantic_compiler.py](src/context/semantic_compiler.py) | Progressive-disclosure, token-budgeted context assembly |
| Context Engineering | [src/context/memory_manager.py](src/context/memory_manager.py) | Episodic/working memory compaction + context editing (tool-result clearing) |
| Context Engineering | [src/context/kb_lifecycle.py](src/context/kb_lifecycle.py) | Deprecation/effective-date/provenance enforcement |
| Context Engineering | [src/context/long_term_memory.py](src/context/long_term_memory.py) | Sandboxed, cross-session "memory tool" |
| Context Engineering | [src/context/skill_loader.py](src/context/skill_loader.py) | Agent Skills-style progressive disclosure for whole domain packs |
| Context Engineering | [src/context/citation_verifier.py](src/context/citation_verifier.py) | Verifies cited spans actually appear in their source document |
| Harness Engineering | [src/harness/router.py](src/harness/router.py) | System 1 (deterministic) vs. System 2 (reasoning) routing |
| Harness Engineering | [src/harness/feedforward_guards.py](src/harness/feedforward_guards.py) | Pre-execution RBAC + schema validation |
| Harness Engineering | [src/harness/feedback_sensors.py](src/harness/feedback_sensors.py) | Post-execution independent critic + retry/fallback |
| Harness Engineering | [src/harness/loop_governor.py](src/harness/loop_governor.py) | Session-level circuit breaker (hops/cost/wall-clock), independent of retries |
| Harness Engineering | [src/harness/workflow_patterns.py](src/harness/workflow_patterns.py) | Generic prompt-chaining/parallelization/orchestrator-workers primitives |
| Harness Engineering | [src/harness/orchestrator.py](src/harness/orchestrator.py) | Wires the above into one request path |
| FinOps Governance | [src/finops/meter.py](src/finops/meter.py) | Per-request telemetry (incl. cache tokens) + monthly P&L |
| FinOps Governance | [src/finops/gate_evaluator.py](src/finops/gate_evaluator.py) | Automated 5-Gate Scale-Up Readiness evaluation |
| Model Adapter | [src/providers/](src/providers/) | Vendor-agnostic `LLMProvider` interface (local stub, LiteLLM, MCP tool adapter) |

## 2. Non-negotiable invariants

1. **Domain logic lives in YAML, not Python.** Adding/changing a domain
   (`configs/domain_*.yaml`) must never require editing `src/`. If you find
   yourself hardcoding a domain-specific string in `src/`, stop and move it
   to config.
2. **Rule conditions are evaluated only through `src/common/safe_eval.py`.**
   Never call Python's `eval()`/`exec()` against a config string. Any new
   rule-like construct must go through the restricted AST evaluator.
3. **Feedforward guards run before every tool/action execution, not after.**
   RBAC and schema checks are pure Python against config -- they must never
   depend on a model call to decide whether they pass. This applies equally
   to MCP tool calls (`src/providers/mcp_adapter.py`) and long-term-memory
   reads/writes (`AgentHarness.memory_read`/`memory_write`) -- there is no
   tool category that bypasses RBAC.
4. **Feedback sensors are independent of the generating model.** The critic
   must never be "the same model asked to grade itself." It is deterministic,
   structural, and auditable.
5. **`simulate_approve_all` and `disable_deprecation_filter` must default to
   `False`/disabled everywhere** (CLI flags, constructor defaults, YAML).
   They exist solely to power the anti-pattern demo described in the README
   and must never be the default production posture.
6. **The deprecation filter and the feedback critic are independently
   configured.** Disabling the context-layer deprecation filter
   (`--disable-deprecation-filter`) does not by itself disable the
   feedback-sensor citation check -- that is intentional defense-in-depth.
   Only `--simulate-approve-all` bypasses the critic. Demonstrating "silent"
   governance failure requires combining both flags deliberately (see
   `make demo-anti-pattern`).
7. **Gates are AND-ed, never averaged.** `src/finops/gate_evaluator.py` must
   keep each of the 5 gates as an independent pass/fail; a strong score on
   one gate must never compensate for a failing gate. `cache_hit_rate` is
   informational only on Gate 1 -- it must never itself gate pass/fail.
8. **Providers are swappable without touching the harness.** All System 2
   calls go through `src/providers/base.py`'s `LLMProvider` protocol. New
   vendors are added as new provider modules, never by special-casing a
   vendor inside `router.py` or `orchestrator.py`.
9. **The session loop governor is always on.** `AgentHarness` always
   constructs a `LoopGovernor` (generous defaults if unconfigured); it must
   never be optional-off by default. A budget breach fails safe to human
   review -- it must never raise an uncaught exception into the request path.
10. **Changing the thinking budget/effort between otherwise-identical
    requests must invalidate the (simulated or real) prompt cache.** See
    `src/providers/local_stub.py`'s cache-key construction -- don't
    "optimize" this away; it is the behavior being demonstrated.
11. **Context editing and long-term memory are independently configured,
    like #6 above.** `harness.context_editing.trigger_tokens` controls
    whether old tool results are cleared at all; a `long_term_memory` store
    being configured only controls whether cleared content is *snapshotted*
    first. Neither implies the other.

## 3. Where things are tested

Every module above has a matching `tests/test_<module>.py`. The golden
dataset in [evals/golden_dataset.py](evals/golden_dataset.py) is the shared
fixture for `make demo`, `evals/regression_suite.py`, and
`evals/gate_runner.py` -- keep new domain cases there, not duplicated across
callers.

## 4. Background reading

Each module's docstring links to the specific source that motivates its
design: either a deep-dive post at
[articles.namitsehgal.com](https://articles.namitsehgal.com), or (for the
modules in section 2, items 9-11 above) the relevant Anthropic/Claude
documentation page. Read those before proposing an architectural change to
that module.

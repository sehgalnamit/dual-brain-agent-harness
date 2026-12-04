# dual-brain-agent-harness

**Reference Architecture for Context Engineering, Deterministic Harness Controls, and AI Unit-Economics Governance**

[![CI](https://github.com/sehgalnamit/dual-brain-agent-harness/actions/workflows/ci.yml/badge.svg)](https://github.com/sehgalnamit/dual-brain-agent-harness/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](pyproject.toml)

A **production-grade, domain-swappable blueprint** for the three bottlenecks
that stall most enterprise agent projects between pilot and production:

1. **Context rot** -- unbounded prompts and stale knowledge silently degrade quality.
2. **Unbounded agent loops** -- no deterministic boundary between "fast and safe"
   and "slow and expensive" reasoning, and no independent check on the model's
   own output.
3. **Unproven P&L unit economics** -- demos look great; nobody can show the
   monthly net benefit, the payback math, or whether "approve all" is
   quietly inflating acceptance-rate KPIs while destroying quality.

This repo turns the architecture described across
[articles.namitsehgal.com](https://articles.namitsehgal.com) into working,
cloneable, tested code -- worked as an **Insurance Claims Triage** domain
adapter, but swappable to FinTech, Healthcare, or Enterprise Support in one
YAML edit (see [`configs/domain_template.yaml`](configs/domain_template.yaml)).

## Architecture

```mermaid
flowchart TD
    subgraph Context["Context Engineering Layer"]
        SC["semantic_compiler.py\nProgressive disclosure + token budget"]
        MM["memory_manager.py\nEpisodic vs. working memory"]
        KB["kb_lifecycle.py\nDeprecation + provenance filter"]
    end

    subgraph Harness["Harness Engineering Layer"]
        RT["router.py\nSystem 1 (deterministic) vs. System 2 (reasoning)"]
        FF["feedforward_guards.py\nPre-execution RBAC + schema"]
        FB["feedback_sensors.py\nIndependent critic + retry/fallback"]
    end

    subgraph FinOps["FinOps / Unit-Economics Layer"]
        ME["meter.py\nPer-request telemetry -> monthly P&L"]
        GE["gate_evaluator.py\n5-Gate Scale-Up Readiness"]
    end

    Q["Request (query + fact sheet)"] --> SC
    SC --> MM
    SC --> KB
    SC --> RT
    RT -- "System 1 match" --> FF
    RT -- "System 2 escalation" --> PR["providers/*\nModel-agnostic adapter"]
    PR --> FB
    FF --> FB
    FB -- retry --> PR
    FB -- pass/fallback --> ME
    ME --> GE
    GE --> RPT["reports/gate_report.{json,md}"]

    click SC "https://articles.namitsehgal.com/bridging-systems-and-intelligence-ontologies-semantic-layers-data-products-and-udp-2-0-in-bfsi" "UDP 2.0, Ontologies & Semantic Layers"
    click RT "https://articles.namitsehgal.com/the-dual-brain-enterprise-why-system-1-architecture-is-the-missing-engine-in-ai-platforms" "The Dual-Brain Enterprise"
    click GE "https://articles.namitsehgal.com/from-ai-poc-to-p-l-scale-unit-economics-fallback-math-and-product-evaluation-gates" "From AI PoC to P&L Scale"
```

| Module | Article deep-dive |
|---|---|
| `src/harness/router.py` (System 1 vs. System 2) | [The Dual-Brain Enterprise: Why System 1 Architecture is the Missing Engine in AI Platforms](https://articles.namitsehgal.com/the-dual-brain-enterprise-why-system-1-architecture-is-the-missing-engine-in-ai-platforms) |
| `src/context/semantic_compiler.py` (ontology, progressive disclosure) | [Bridging Systems and Intelligence: Ontologies, Semantic Layers, Data Products, and UDP 2.0 in BFSI](https://articles.namitsehgal.com/bridging-systems-and-intelligence-ontologies-semantic-layers-data-products-and-udp-2-0-in-bfsi) |
| `src/finops/meter.py` & `src/finops/gate_evaluator.py` | [From AI PoC to P&L Scale: Unit Economics, Fallback Math, and Product Evaluation Gates](https://articles.namitsehgal.com/from-ai-poc-to-p-l-scale-unit-economics-fallback-math-and-product-evaluation-gates) |

## Claude-inspired governance & context features

Beyond the three core layers above, this repo also implements the
production-grade agent patterns Anthropic has published for Claude --
not as copies of Claude's APIs, but as the equivalent deterministic,
offline-testable mechanism inside *this* harness:

| Feature | Module | Mirrors (Anthropic/Claude) |
|---|---|---|
| Prompt-cache-aware FinOps metering | `src/finops/meter.py` (`estimate_variable_cost_usd`, `UnitEconomicsMeter.cache_hit_rate`) | [Prompt caching & extended thinking](https://platform.claude.com/docs/en/build-with-claude/extended-thinking) -- cache reads bill at a steep discount; changing thinking budget/effort invalidates the cache |
| Session-level loop governor | `src/harness/loop_governor.py` | Claude Code's bounded sub-agent delegation depth + context budget management |
| Long-term memory + context editing | `src/context/long_term_memory.py`, `src/context/memory_manager.py` | [Context editing & the `memory` tool](https://platform.claude.com/docs/en/build-with-claude/context-editing) |
| Agent Skills-style domain packs | `src/context/skill_loader.py`, `configs/skills/*/SKILL.md` | [Agent Skills](https://www.anthropic.com/research/equipping-agents-for-the-real-world-with-agent-skills) progressive disclosure |
| Formal workflow-pattern library | `src/harness/workflow_patterns.py` | [Building Effective Agents](https://www.anthropic.com/research/building-effective-agents) (prompt chaining, parallelization, orchestrator-workers; routing/evaluator-optimizer already live in `router.py`/`feedback_sensors.py`) |
| MCP tool adapter | `src/providers/mcp_adapter.py` | Claude's [MCP connector](https://claude.com/resources/articles/agent-capabilities-api) -- every MCP tool call still passes through `feedforward_guards` RBAC |
| Thinking-budget governance | `src/providers/base.py`, `routing.system2.thinking_budget_tokens`/`effort` | [Extended thinking](https://platform.claude.com/docs/en/build-with-claude/extended-thinking) `budget_tokens`/effort controls |
| Citation-span verification | `src/context/citation_verifier.py` | [Citations](https://platform.claude.com/docs/en/build-with-claude/citations) -- grounds every citation in an exact source span, catching fabricated quotes |

See [AGENTS.md](AGENTS.md) for how each of these plugs into the request path.

## Repository structure

```
dual-brain-agent-harness/
├── AGENTS.md                        # Concise agent map & architectural invariants
├── configs/
│   ├── domain_insurance_claims.yaml # Worked example (default domain)
│   ├── domain_template.yaml         # 5-Minute Customizer -- copy & edit for your domain
│   └── skills/                      # Agent Skills-style domain packs (SKILL.md + reference.md)
├── src/
│   ├── common/                      # safe_eval.py (restricted rule grammar), domain_config.py
│   ├── context/                     # semantic_compiler, memory_manager, kb_lifecycle,
│   │                                 # long_term_memory, skill_loader, citation_verifier
│   ├── harness/                     # router, feedforward_guards, feedback_sensors, orchestrator,
│   │                                 # loop_governor, workflow_patterns
│   ├── finops/                      # meter, gate_evaluator
│   ├── providers/                   # base, local_stub, litellm_provider, mcp_adapter, registry
│   ├── api/main.py                  # FastAPI surface
│   └── cli.py                       # `python -m src.cli demo ...`
├── evals/
│   ├── golden_dataset.py            # Shared golden/regression cases
│   ├── regression_suite.py          # Golden-dataset regression runner
│   ├── gate_runner.py               # 5-Gate readiness report runner
│   └── sme_review_app.py            # Streamlit SME review & golden-dataset exporter
├── tests/                           # pytest suite, one file per module
├── docs/deployment/                 # AZURE.md, GCP.md deep-dive guides
├── deployment/                      # deploy_azure.sh, deploy_gcp.sh
├── docker-compose.yml / Dockerfile
└── Makefile                         # make demo | eval | gate-report | sme-review | test
```

## Quickstart (local)

```bash
python -m venv .venv
. .venv/Scripts/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt

make demo            # scripted end-to-end run through the harness, no server needed
make test             # full pytest suite
make eval              # golden-dataset regression suite
make gate-report      # 5-Gate Scale-Up Readiness report -> reports/gate_report.{json,md}
make serve             # FastAPI service on http://localhost:8080 (docs at /docs)
make sme-review        # Streamlit SME review UI on http://localhost:8501
```

See [docs/deployment/LOCAL.md](docs/deployment/LOCAL.md) for the full local
walkthrough (including Docker Compose), and
[docs/deployment/AZURE.md](docs/deployment/AZURE.md) /
[docs/deployment/GCP.md](docs/deployment/GCP.md) for cloud deployment.

## The 5-Minute Customizer

Swapping domains is a YAML edit, not a code change:

```bash
cp configs/domain_template.yaml configs/domain_my_use_case.yaml
# edit ontology, rbac, routing rules, and finops assumptions in the new file
make demo DOMAIN=configs/domain_my_use_case.yaml
make gate-report DOMAIN=configs/domain_my_use_case.yaml
```

Every layer (`src/context`, `src/harness`, `src/finops`) reads the same
config -- there is no per-domain code path to maintain.

## Model-agnostic providers

`routing.system2.provider` in any domain config selects the System 2 model:

- `local_stub` (default) -- deterministic, offline, zero API keys. Used by
  the full test suite and CI.
- `litellm:<model>` -- any of [LiteLLM](https://docs.litellm.ai/)'s 100+
  supported models, e.g. `litellm:gpt-4o`, `litellm:claude-3-5-sonnet-20241022`,
  `litellm:gemini/gemini-1.5-pro`, or `litellm:ollama/llama3` for a fully
  local frontier model. Install with `pip install -r requirements-dev.txt`
  and set the relevant provider API key as an environment variable.

This lets you benchmark "a cheaper model inside a strong harness" against
"a frontier model in a minimal harness" by changing one config line.

## Anti-pattern simulators

```bash
make demo-anti-pattern
# equivalent to:
python -m src.cli demo --simulate-approve-all --disable-deprecation-filter
```

- `--disable-deprecation-filter` lets stale/superseded KB documents leak into
  context. On its own, the independent feedback critic (`feedback_sensors.py`)
  still catches the citation and routes to human fallback -- a demonstration
  of defense-in-depth.
- `--simulate-approve-all` bypasses that critic entirely (the model "grades
  itself").
- **Combined**, they reproduce the "Approve All" rubber-stamping trap from
  [From AI PoC to P&L Scale](https://articles.namitsehgal.com/from-ai-poc-to-p-l-scale-unit-economics-fallback-math-and-product-evaluation-gates):
  acceptance-rate KPIs look perfect while a citation to a superseded document
  silently reaches the output. `evals/gate_runner.py`'s Gate 2 (KPI Integrity)
  is designed to catch exactly this pattern in aggregate telemetry.

## The 5 Gates

`make gate-report` runs `evals/gate_runner.py`, which AND-s (never averages)
five independent gates before declaring a use case scale-ready:

| Gate | Checks |
|---|---|
| G1 Business Value & Payback | Net monthly benefit clears the configured floor and hits the payback-month target |
| G2 KPI Integrity | Flags suspiciously high acceptance rates that lack matching QA sampling (the "Approve All" guard) |
| G3 Reliability | Fallback rate and System 1 coverage are within bounds |
| G4 Risk & Compliance | Deprecation filter and RBAC enforcement are both switched on |
| G5 Scale Readiness | Golden-dataset regression suite pass rate clears the bar |

> **Note:** the bundled 7-case golden set is tuned for *routing-logic
> regression coverage* (balanced System 1/System 2 cases), not a
> representative production traffic mix. Running `make gate-report` against
> it out of the box will typically fail G1 and G3 for exactly that reason --
> see the module docstring in [evals/gate_runner.py](evals/gate_runner.py).
> Wire real production telemetry before using this for an actual go/no-go call.

Gate 1's details also surface `cache_hit_rate` (informational, see above) --
a low rate on a System 2-heavy workload is usually the fastest lever to pull
before touching anything else.

## Session-level loop governance

`src/harness/loop_governor.py` is a circuit breaker independent of
`feedback_sensors.py`'s per-request retry cap: it bounds a *session's*
cumulative System 2 hops and cost, and each request's wall-clock time,
mirroring how Claude Code hard-caps sub-agent delegation depth rather than
relying only on per-call retry logic. It is always active (generous
defaults: 50 hops / $50 / 30s) -- override it per-domain under
`harness.loop_governor` in your config, or pass a custom
`LoopGovernor` into `AgentHarness`. A budget breach never raises into the
request path; it fails safe to human review, exactly like any other
feedback-sensor fallback.

## Long-term memory, context editing, and Agent Skills

- **Long-term memory** (`src/context/long_term_memory.py`): an optional,
  sandboxed, cross-session file store -- pass `long_term_memory=` to
  `AgentHarness` and call `harness.memory_write(role, path, content)` /
  `harness.memory_read(role, path)`, both RBAC-gated like any other tool.
- **Context editing** (`src/context/memory_manager.py`): set
  `harness.context_editing.trigger_tokens` in a domain config to clear
  older tool-call results once accumulated tokens cross that threshold
  (keeping the most recent `keep_last`). If a `long_term_memory` store is
  configured, cleared results are snapshotted there first.
- **Agent Skills** (`src/context/skill_loader.py` + `configs/skills/`): ship
  a domain as a `SKILL.md` pack with a 2-3 level progressive disclosure
  (frontmatter -> body -> bundled reference files). Pass
  `skill_loader=SkillLoader("configs/skills")` to `AgentHarness` and it will
  lazily pull in a skill's `reference.md` only when a query matches that
  skill's description.

## Workflow patterns

`src/harness/workflow_patterns.py` names and implements Anthropic's five
canonical agent-workflow patterns from
[Building Effective Agents](https://www.anthropic.com/research/building-effective-agents):
**routing** (`router.py`) and **evaluator-optimizer** (`feedback_sensors.py`'s
retry loop) already live elsewhere in this repo; `prompt_chain`,
`parallel_fanout`, and `orchestrator_workers` are generic, LLM-independent
primitives you can compose for the other three.

## MCP tool adapter

`src/providers/mcp_adapter.py` lets System 2 call tools on any remote MCP
server -- the same protocol this repo's own tooling runs on -- while every
call still passes through `feedforward_guards.check_rbac` first, exactly
like a native tool. See the module docstring for the optional `mcp` package
install (`pip install mcp`) needed only for the real stdio-transport helper;
the RBAC-gating logic itself has zero dependency on it.

## Testing

```bash
make test            # pytest -q
make lint              # ruff check src evals tests
```

Every `src/` module has a matching `tests/test_<module>.py`; the full suite
(160+ tests) runs fully offline (the default `local_stub` provider makes
zero network calls, and `litellm`/`mcp` optional-dependency code paths are
either skipped or tested against fakes when not installed).

## License

[MIT](LICENSE) -- fork it, rename it, replace the domain, ship it.

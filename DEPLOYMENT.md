# Deployment Guide

Three supported paths, in increasing order of production-readiness:

| Path | Guide | Use when |
|---|---|---|
| Local (Python or Docker Compose) | [docs/deployment/LOCAL.md](docs/deployment/LOCAL.md) | Developing, running `make demo`/`make eval`/`make gate-report`, or the SME review UI |
| Azure (Container Apps) | [docs/deployment/AZURE.md](docs/deployment/AZURE.md) | Deploying the FastAPI harness behind Azure, with Key Vault + Azure Cache for Redis |
| GCP (Cloud Run) | [docs/deployment/GCP.md](docs/deployment/GCP.md) | Deploying the FastAPI harness behind GCP, with Secret Manager + Memorystore |

All three run the exact same container (see [Dockerfile](Dockerfile)) --
the only difference between environments is which domain config and which
`routing.system2.provider` you point at, and how secrets/env vars are
supplied. Nothing in `src/` is cloud-specific.

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `DOMAIN_CONFIG` | `configs/domain_insurance_claims.yaml` | Which domain adapter the API/CLI loads |
| `LLM_PROVIDER` | (unused by code directly; set `routing.system2.provider` in the domain YAML instead) | Documented for clarity; override by editing the domain config or forking it per environment |
| `REDIS_URL` | unset | Reserved for a production `StateStore`/semantic-cache backend; the reference implementation ships with in-memory defaults (see [AGENTS.md](AGENTS.md) for the extension point) |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GEMINI_API_KEY` / ... | unset | Only required if `routing.system2.provider` is set to `litellm:<model>` for that vendor |

## Quick local run

```bash
pip install -r requirements-dev.txt
make serve            # http://localhost:8080/docs
make gate-report      # reports/gate_report.{json,md}
```

See [docs/deployment/LOCAL.md](docs/deployment/LOCAL.md) for the full
Docker Compose walkthrough (API + Redis + SME review UI).

# Local Deployment

## Option A -- Python virtualenv (fastest inner loop)

```bash
python -m venv .venv
. .venv/Scripts/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
                                   # macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt

make demo                         # scripted end-to-end run, no server
make demo-anti-pattern            # same, with both anti-pattern flags on
make test                         # pytest -q
make eval                         # golden-dataset regression suite
make gate-report                  # reports/gate_report.{json,md}
make serve                        # FastAPI on http://localhost:8080 (OpenAPI docs at /docs)
make sme-review                   # Streamlit SME review UI on http://localhost:8501
```

By default every command runs against the `local_stub` provider -- fully
offline, deterministic, zero API keys. To use a real frontier model instead,
edit `routing.system2.provider` in your domain config to
`litellm:<model-name>` (e.g. `litellm:gpt-4o`) and export the matching
provider API key (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`,
...) before running.

## Option B -- Docker Compose (API + Redis + SME review UI)

```bash
docker compose up --build
```

This starts three services (see [docker-compose.yml](../../docker-compose.yml)):

| Service | Port | Purpose |
|---|---|---|
| `harness` | `8080` | FastAPI app (`src/api/main.py`) |
| `redis` | `6379` | Reserved for a production session-store/semantic-cache backend |
| `sme-review` | `8501` | Streamlit SME review UI (`evals/sme_review_app.py`) |

Verify it's up:

```bash
curl http://localhost:8080/healthz
curl -X POST http://localhost:8080/v1/triage -H "Content-Type: application/json" -d "{\"session_id\":\"demo\",\"query\":\"small clean claim\",\"facts\":{\"amount_claimed\":500,\"fraud_score\":0.05,\"policy_active\":true,\"days_since_loss\":1,\"ambiguous_coverage\":false}}"
```

Stop everything with `docker compose down` (or `make docker-down`).

## Windows without `make`

The `Makefile` targets are thin wrappers; if you don't have `make` on
Windows (e.g. via [Git for Windows](https://gitforwindows.org/) or
`choco install make`), run the underlying command directly, for example:

```powershell
python -m src.cli demo --domain configs/domain_insurance_claims.yaml
python -m pytest -q
python -m evals.regression_suite --domain configs/domain_insurance_claims.yaml
python -m evals.gate_runner --domain configs/domain_insurance_claims.yaml
python -m uvicorn src.api.main:app --reload --port 8080
python -m streamlit run evals/sme_review_app.py
```

## Troubleshooting

- **`ModuleNotFoundError: No module named 'src'`** -- run commands from the
  repository root, or `pip install -e .` so the `src`/`evals` packages are
  importable from anywhere.
- **`make gate-report` fails Gate 1/Gate 3** -- expected out of the box; see
  the note in the main [README.md](../../README.md#the-5-gates). The bundled
  golden set is a routing-regression fixture, not a production traffic
  sample.
- **LiteLLM provider raises `ImportError`** -- install the optional
  dependency: `pip install litellm` (already included in
  `requirements-dev.txt`).

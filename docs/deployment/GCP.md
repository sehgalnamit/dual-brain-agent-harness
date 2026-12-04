# GCP Deployment (Cloud Run)

Target architecture: **Artifact Registry** → **Cloud Build** → **Cloud Run**
for the FastAPI harness, **Secret Manager** for provider API keys, and
optionally **Memorystore for Redis** if you extend `StateStore`
([src/context/memory_manager.py](../../src/context/memory_manager.py)) for a
multi-instance deployment.

## Prerequisites

- [gcloud CLI](https://cloud.google.com/sdk/docs/install), authenticated: `gcloud auth login`
- A GCP project with billing enabled and the `run.googleapis.com`,
  `artifactregistry.googleapis.com`, `cloudbuild.googleapis.com`, and
  `secretmanager.googleapis.com` APIs enabled

## One-command deploy

```bash
chmod +x deployment/deploy_gcp.sh
./deployment/deploy_gcp.sh \
  --project my-gcp-project \
  --region us-central1 \
  --service dual-brain-harness \
  --domain-config configs/domain_insurance_claims.yaml
```

See [deployment/deploy_gcp.sh](../../deployment/deploy_gcp.sh) for every
flag.

## What the script does

1. Enables the required APIs (idempotent).
2. Creates an Artifact Registry Docker repository (if missing).
3. Builds the image from [Dockerfile](../../Dockerfile) with `gcloud builds
   submit` (no local Docker daemon required) and pushes it to Artifact
   Registry.
4. Deploys to Cloud Run with `DOMAIN_CONFIG` as an environment variable,
   `--allow-unauthenticated` for the demo (tighten this for production -- see
   below), and sensible CPU/memory/concurrency defaults.
5. Optionally wires `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GEMINI_API_KEY`
   from Secret Manager if you pass `--with-litellm-secrets`.
6. Prints the service URL and runs a `/healthz` smoke test.

## Manual steps (if you prefer not to run the script)

```bash
gcloud services enable run.googleapis.com artifactregistry.googleapis.com cloudbuild.googleapis.com

gcloud artifacts repositories create dual-brain-harness-repo \
  --repository-format=docker --location=us-central1

gcloud builds submit --tag us-central1-docker.pkg.dev/$PROJECT/dual-brain-harness-repo/dual-brain-agent-harness:latest .

gcloud run deploy dual-brain-harness \
  --image us-central1-docker.pkg.dev/$PROJECT/dual-brain-harness-repo/dual-brain-agent-harness:latest \
  --region us-central1 --platform managed \
  --port 8080 --cpu 1 --memory 1Gi --concurrency 40 \
  --set-env-vars DOMAIN_CONFIG=configs/domain_insurance_claims.yaml \
  --allow-unauthenticated
```

## Locking it down for production

- Remove `--allow-unauthenticated` and front the service with
  **Identity-Aware Proxy** or an API gateway that validates a service
  account / OIDC token per caller role (pair with
  `src/harness/feedforward_guards.py`'s RBAC roles).
- Store provider API keys in **Secret Manager** and mount them with
  `--set-secrets` rather than plain `--set-env-vars`.
- Use **Cloud Scheduler** + a small Cloud Run Job to run `make gate-report`
  on a cadence and write `reports/gate_report.json` to a GCS bucket for your
  scale-up review cadence.

## Cost notes

Cloud Run bills per request/vCPU-second with scale-to-zero by default -- a
good fit for a reference/demo deployment. Feed your observed
request volume, p50/p95 latency, and Cloud Run billing into
`finops.monthly_volume` / `finops.fixed_monthly_platform_cost_usd` in your
domain config so Gate 1 reflects real infrastructure spend.

## Teardown

```bash
gcloud run services delete dual-brain-harness --region us-central1 --quiet
gcloud artifacts repositories delete dual-brain-harness-repo --location us-central1 --quiet
```

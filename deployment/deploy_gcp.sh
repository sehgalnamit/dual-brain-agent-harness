#!/usr/bin/env bash
# Deploy the dual-brain-agent-harness FastAPI service to Google Cloud Run.
# See docs/deployment/GCP.md for the full walkthrough.
set -euo pipefail

PROJECT=""
REGION="us-central1"
SERVICE="dual-brain-harness"
REPO="dual-brain-harness-repo"
DOMAIN_CONFIG="configs/domain_insurance_claims.yaml"
ALLOW_UNAUTHENTICATED="true"
WITH_LITELLM_SECRETS="false"

usage() {
  cat <<EOF
Usage: $0 --project PROJECT_ID [options]

  --project PROJECT_ID          GCP project ID (required)
  --region REGION                 GCP region (default: ${REGION})
  --service NAME                   Cloud Run service name (default: ${SERVICE})
  --repo NAME                       Artifact Registry repo name (default: ${REPO})
  --domain-config PATH              Domain YAML baked into DOMAIN_CONFIG env var (default: ${DOMAIN_CONFIG})
  --no-allow-unauthenticated          Require IAM auth on the deployed service
  --with-litellm-secrets                 Wire OPENAI_API_KEY/ANTHROPIC_API_KEY/GEMINI_API_KEY from Secret Manager
                                           (secrets named openai-api-key / anthropic-api-key / gemini-api-key must
                                           already exist in Secret Manager)
  -h, --help                               Show this help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project) PROJECT="$2"; shift 2 ;;
    --region) REGION="$2"; shift 2 ;;
    --service) SERVICE="$2"; shift 2 ;;
    --repo) REPO="$2"; shift 2 ;;
    --domain-config) DOMAIN_CONFIG="$2"; shift 2 ;;
    --no-allow-unauthenticated) ALLOW_UNAUTHENTICATED="false"; shift 1 ;;
    --with-litellm-secrets) WITH_LITELLM_SECRETS="true"; shift 1 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1"; usage; exit 1 ;;
  esac
done

if [[ -z "${PROJECT}" ]]; then
  echo "Error: --project is required" >&2
  usage
  exit 1
fi

echo "==> Enabling required APIs"
gcloud services enable run.googleapis.com artifactregistry.googleapis.com cloudbuild.googleapis.com \
  --project "${PROJECT}" --quiet

echo "==> Ensuring Artifact Registry repo '${REPO}' in ${REGION}"
gcloud artifacts repositories describe "${REPO}" --location "${REGION}" --project "${PROJECT}" --quiet \
  >/dev/null 2>&1 || \
gcloud artifacts repositories create "${REPO}" \
  --repository-format=docker --location "${REGION}" --project "${PROJECT}" --quiet

IMAGE="${REGION}-docker.pkg.dev/${PROJECT}/${REPO}/dual-brain-agent-harness:latest"

echo "==> Building and pushing image via Cloud Build (no local Docker required)"
gcloud builds submit --tag "${IMAGE}" --project "${PROJECT}" .

AUTH_FLAG="--allow-unauthenticated"
[[ "${ALLOW_UNAUTHENTICATED}" == "false" ]] && AUTH_FLAG="--no-allow-unauthenticated"

DEPLOY_ARGS=(
  run deploy "${SERVICE}"
  --image "${IMAGE}"
  --project "${PROJECT}" --region "${REGION}" --platform managed
  --port 8080 --cpu 1 --memory 1Gi --concurrency 40
  --set-env-vars "DOMAIN_CONFIG=${DOMAIN_CONFIG}"
  ${AUTH_FLAG}
)

if [[ "${WITH_LITELLM_SECRETS}" == "true" ]]; then
  DEPLOY_ARGS+=(--set-secrets "OPENAI_API_KEY=openai-api-key:latest,ANTHROPIC_API_KEY=anthropic-api-key:latest,GEMINI_API_KEY=gemini-api-key:latest")
fi

echo "==> Deploying Cloud Run service '${SERVICE}'"
gcloud "${DEPLOY_ARGS[@]}"

SERVICE_URL="$(gcloud run services describe "${SERVICE}" --project "${PROJECT}" --region "${REGION}" \
  --format='value(status.url)')"

echo "==> Service deployed at: ${SERVICE_URL}"
echo "==> Smoke-testing /healthz"
curl -sf "${SERVICE_URL}/healthz" && echo " -- OK" || echo " -- FAILED (may require auth if --no-allow-unauthenticated was used)"

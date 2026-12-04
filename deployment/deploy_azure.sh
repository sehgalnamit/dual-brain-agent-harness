#!/usr/bin/env bash
# Deploy the dual-brain-agent-harness FastAPI service to Azure Container Apps.
# See docs/deployment/AZURE.md for the full walkthrough.
set -euo pipefail

RESOURCE_GROUP="dual-brain-harness-rg"
LOCATION="eastus"
APP_NAME="dual-brain-harness"
ACR_NAME="dualbrainharnessacr"
DOMAIN_CONFIG="configs/domain_insurance_claims.yaml"
WITH_LITELLM_SECRETS="false"
OPENAI_KEY=""
ANTHROPIC_KEY=""
GEMINI_KEY=""

usage() {
  cat <<EOF
Usage: $0 [options]

  --resource-group NAME       Azure resource group (default: ${RESOURCE_GROUP})
  --location LOCATION         Azure region (default: ${LOCATION})
  --app-name NAME              Container App name (default: ${APP_NAME})
  --acr-name NAME               Azure Container Registry name (default: ${ACR_NAME}, must be globally unique)
  --domain-config PATH          Domain YAML baked into DOMAIN_CONFIG env var (default: ${DOMAIN_CONFIG})
  --with-litellm-secrets         Also wire provider API keys as Container App secrets
  --openai-key KEY                Value for OPENAI_API_KEY secret
  --anthropic-key KEY              Value for ANTHROPIC_API_KEY secret
  --gemini-key KEY                  Value for GEMINI_API_KEY secret
  -h, --help                        Show this help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --resource-group) RESOURCE_GROUP="$2"; shift 2 ;;
    --location) LOCATION="$2"; shift 2 ;;
    --app-name) APP_NAME="$2"; shift 2 ;;
    --acr-name) ACR_NAME="$2"; shift 2 ;;
    --domain-config) DOMAIN_CONFIG="$2"; shift 2 ;;
    --with-litellm-secrets) WITH_LITELLM_SECRETS="true"; shift 1 ;;
    --openai-key) OPENAI_KEY="$2"; shift 2 ;;
    --anthropic-key) ANTHROPIC_KEY="$2"; shift 2 ;;
    --gemini-key) GEMINI_KEY="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1"; usage; exit 1 ;;
  esac
done

echo "==> Ensuring resource group '${RESOURCE_GROUP}' in '${LOCATION}'"
az group create --name "${RESOURCE_GROUP}" --location "${LOCATION}" --output none

echo "==> Ensuring Azure Container Registry '${ACR_NAME}'"
az acr create --name "${ACR_NAME}" --resource-group "${RESOURCE_GROUP}" \
  --sku Basic --admin-enabled true --output none 2>/dev/null || true

echo "==> Building and pushing image via az acr build (no local Docker required)"
az acr build --registry "${ACR_NAME}" --image dual-brain-agent-harness:latest .

ACR_LOGIN_SERVER="$(az acr show --name "${ACR_NAME}" --query loginServer -o tsv)"

echo "==> Ensuring Container Apps extension + environment"
az extension add --name containerapp --upgrade --only-show-errors || true
az containerapp env create --name "${APP_NAME}-env" --resource-group "${RESOURCE_GROUP}" \
  --location "${LOCATION}" --output none 2>/dev/null || true

ENV_VARS=(DOMAIN_CONFIG="${DOMAIN_CONFIG}")
SECRET_ARGS=()
if [[ "${WITH_LITELLM_SECRETS}" == "true" ]]; then
  [[ -n "${OPENAI_KEY}" ]] && SECRET_ARGS+=(openai-api-key="${OPENAI_KEY}") && ENV_VARS+=(OPENAI_API_KEY=secretref:openai-api-key)
  [[ -n "${ANTHROPIC_KEY}" ]] && SECRET_ARGS+=(anthropic-api-key="${ANTHROPIC_KEY}") && ENV_VARS+=(ANTHROPIC_API_KEY=secretref:anthropic-api-key)
  [[ -n "${GEMINI_KEY}" ]] && SECRET_ARGS+=(gemini-api-key="${GEMINI_KEY}") && ENV_VARS+=(GEMINI_API_KEY=secretref:gemini-api-key)
fi

echo "==> Deploying Container App '${APP_NAME}'"
ACR_CREDS_USER="$(az acr credential show --name "${ACR_NAME}" --query username -o tsv)"
ACR_CREDS_PASS="$(az acr credential show --name "${ACR_NAME}" --query passwords[0].value -o tsv)"

if az containerapp show --name "${APP_NAME}" --resource-group "${RESOURCE_GROUP}" --output none 2>/dev/null; then
  az containerapp update --name "${APP_NAME}" --resource-group "${RESOURCE_GROUP}" \
    --image "${ACR_LOGIN_SERVER}/dual-brain-agent-harness:latest" \
    --set-env-vars "${ENV_VARS[@]}" --output none
else
  CREATE_ARGS=(
    --name "${APP_NAME}" --resource-group "${RESOURCE_GROUP}"
    --environment "${APP_NAME}-env"
    --image "${ACR_LOGIN_SERVER}/dual-brain-agent-harness:latest"
    --registry-server "${ACR_LOGIN_SERVER}" --registry-username "${ACR_CREDS_USER}" --registry-password "${ACR_CREDS_PASS}"
    --target-port 8080 --ingress external
    --min-replicas 1 --max-replicas 3 --cpu 0.5 --memory 1.0Gi
    --env-vars "${ENV_VARS[@]}"
  )
  if [[ ${#SECRET_ARGS[@]} -gt 0 ]]; then
    CREATE_ARGS+=(--secrets "${SECRET_ARGS[@]}")
  fi
  az containerapp create "${CREATE_ARGS[@]}" --output none
fi

FQDN="$(az containerapp show --name "${APP_NAME}" --resource-group "${RESOURCE_GROUP}" \
  --query properties.configuration.ingress.fqdn -o tsv)"

echo "==> Service deployed at: https://${FQDN}"
echo "==> Smoke-testing /healthz"
curl -sf "https://${FQDN}/healthz" && echo " -- OK" || echo " -- FAILED (service may still be starting)"

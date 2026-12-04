# Azure Deployment (Container Apps)

Target architecture: **Azure Container Registry (ACR)** → **Azure Container
Apps** for the FastAPI harness, **Azure Key Vault** for provider API keys,
and optionally **Azure Cache for Redis** if you extend `StateStore`
([src/context/memory_manager.py](../../src/context/memory_manager.py)) for a
multi-replica deployment.

## Prerequisites

- [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli) (`az`), logged in: `az login`
- An Azure subscription with the `Microsoft.App`, `Microsoft.ContainerRegistry`,
  and `Microsoft.KeyVault` resource providers registered
- Docker (for local image build/test; `az acr build` can also build remotely without local Docker)

## One-command deploy

```bash
chmod +x deployment/deploy_azure.sh
./deployment/deploy_azure.sh \
  --resource-group dual-brain-harness-rg \
  --location eastus \
  --app-name dual-brain-harness \
  --domain-config configs/domain_insurance_claims.yaml
```

See [deployment/deploy_azure.sh](../../deployment/deploy_azure.sh) for every
flag; it is intentionally readable top-to-bottom rather than hidden behind
abstraction.

## What the script does

1. Creates (or reuses) a resource group.
2. Creates an Azure Container Registry and builds/pushes the image from
   [Dockerfile](../../Dockerfile) with `az acr build` (no local Docker
   daemon required).
3. Creates a Container Apps environment and deploys the image as a Container
   App, injecting `DOMAIN_CONFIG` as an environment variable.
4. Optionally creates a Key Vault and wires `OPENAI_API_KEY` /
   `ANTHROPIC_API_KEY` / `GEMINI_API_KEY` as Container App secrets if you
   pass `--with-litellm-secrets` and the corresponding `--*-key` flags.
5. Prints the public FQDN and runs a `/healthz` smoke test.

## Manual steps (if you prefer not to run the script)

```bash
az group create -n dual-brain-harness-rg -l eastus

az acr create -n dualbrainharnessacr -g dual-brain-harness-rg --sku Basic --admin-enabled true
az acr build -r dualbrainharnessacr -t dual-brain-agent-harness:latest .

az containerapp env create -n dual-brain-harness-env -g dual-brain-harness-rg -l eastus

az containerapp create \
  -n dual-brain-harness -g dual-brain-harness-rg \
  --environment dual-brain-harness-env \
  --image dualbrainharnessacr.azurecr.io/dual-brain-agent-harness:latest \
  --registry-server dualbrainharnessacr.azurecr.io \
  --target-port 8080 --ingress external \
  --env-vars DOMAIN_CONFIG=configs/domain_insurance_claims.yaml \
  --min-replicas 1 --max-replicas 3 --cpu 0.5 --memory 1.0Gi
```

## Observability & FinOps

- Wire **Application Insights** to the Container App (`az monitor
  app-insights component create` + the `APPLICATIONINSIGHTS_CONNECTION_STRING`
  env var) to capture latency/error telemetry alongside the harness's own
  `src/finops/meter.py` output.
- Schedule `make gate-report` as an **Azure Container Apps Job** (or a
  scheduled GitHub Actions run against the deployed endpoint) to regenerate
  `reports/gate_report.{json,md}` on a cadence and upload it to Blob Storage
  for your scale-up review cadence.

## Cost notes

Container Apps bills per vCPU-second/GiB-second with scale-to-zero on the
Consumption plan -- a good default for a reference/demo deployment. For a
production SLA, move to dedicated workload profiles and size `--min-replicas`
accordingly; feed the resulting fixed/variable costs back into
`finops.fixed_monthly_platform_cost_usd` in your domain config so Gate 1
reflects real infrastructure spend.

## Teardown

```bash
az group delete -n dual-brain-harness-rg --yes --no-wait
```

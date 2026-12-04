.PHONY: install install-dev demo serve eval gate-report sme-review test lint docker-up docker-down clean

PYTHON ?= python
DOMAIN ?= configs/domain_insurance_claims.yaml

install:
	$(PYTHON) -m pip install -r requirements.txt

install-dev:
	$(PYTHON) -m pip install -r requirements-dev.txt

## Run a scripted end-to-end demo through the dual-brain harness (no server needed).
demo:
	$(PYTHON) -m src.cli demo --domain $(DOMAIN)

## Run the anti-pattern simulator: approve-all rubber-stamping + disabled deprecation filter.
demo-anti-pattern:
	$(PYTHON) -m src.cli demo --domain $(DOMAIN) --simulate-approve-all --disable-deprecation-filter

## Start the FastAPI harness service locally.
serve:
	$(PYTHON) -m uvicorn src.api.main:app --reload --port 8080

## Run the golden-dataset regression suite.
eval:
	$(PYTHON) -m evals.regression_suite --domain $(DOMAIN)

## Run the full 5-Gate Scale-Up Readiness evaluation and emit reports/gate_report.{json,md}.
gate-report:
	$(PYTHON) -m evals.gate_runner --domain $(DOMAIN)

## Launch the local SME review UI (Streamlit).
sme-review:
	$(PYTHON) -m streamlit run evals/sme_review_app.py

test:
	$(PYTHON) -m pytest -q

lint:
	$(PYTHON) -m ruff check src evals tests

docker-up:
	docker compose up --build

docker-down:
	docker compose down

clean:
	$(PYTHON) -c "import shutil,glob; [shutil.rmtree(p, ignore_errors=True) for p in ['.pytest_cache','.ruff_cache','htmlcov']]"

.PHONY: test lint validate pre-deploy deploy-dev

test:
	uv run pytest tests/ -v --cov=src/predictive_maintenance --cov-report=term-missing

lint:
	uv run ruff check src/ tests/
	uv run ruff format --check src/ tests/

validate:
	databricks bundle validate --profile fe-vm-serverless-sandbox-tjmjb6

pre-deploy: lint test validate

deploy-dev: pre-deploy
	databricks bundle deploy --target dev --profile fe-vm-serverless-sandbox-tjmjb6

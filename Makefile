.PHONY: dev test test-prompts test-all lint format typecheck audit coverage worker beat migrate seed dashboard build up down logs retry-failed ingest-docs cost-report export-jobs healthcheck dlq-stats

# ─── Development ───
dev:
	uvicorn src.main:app --reload --port 8000

# ─── Testing ───
test:
	pytest tests/ -v -m "not slow" --tb=short

test-prompts:
	pytest tests/prompts/ -v -m slow --tb=long

test-prompts-regression:
	pytest tests/prompts/ -v -m regression --tb=long

test-all:
	pytest tests/ -v --tb=short

# ─── Code Quality ───
lint:
	ruff check src/ tests/ --fix
	ruff format --check src/ tests/

format:
	ruff format src/ tests/

typecheck:
	mypy src/ --ignore-missing-imports

audit:
	pip-audit

coverage:
	pytest tests/ -m "not slow" --cov=src --cov-report=term-missing --cov-report=html

# ─── Celery ───
worker:
	celery -A src.celery_app worker --loglevel=info -Q doc-generate,doc-qa,changelog

beat:
	celery -A src.celery_app beat --loglevel=info

# ─── Database ───
migrate:
	alembic upgrade head

seed:
	python scripts/seed_data.py

# ─── Dashboard ───
dashboard:
	streamlit run src/dashboard/app.py --server.port 8501

# ─── Docker ───
build:
	docker compose build

up:
	docker compose up -d

down:
	docker compose down

logs:
	docker compose logs -f

# ─── Utilities ───
retry-failed:
	python scripts/retry_failed_jobs.py

ingest-docs:
	python scripts/ingest_docs.py

cost-report:
	python scripts/cost_report.py

export-jobs:
	python scripts/export_jobs.py

healthcheck:
	python scripts/healthcheck.py

dlq-stats:
	python scripts/dlq_stats.py

backup:
	python scripts/backup_db.py

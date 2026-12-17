ROOT := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
BACKEND := $(ROOT)/backend
PYTHON ?= python3.12
UV ?= uv
VENV := $(BACKEND)/.venv
BIN := $(VENV)/bin

ifneq (,$(wildcard $(ROOT)/.env))
include $(ROOT)/.env
export
endif

FRONTEND := $(ROOT)/frontend
NPM ?= npm

.PHONY: venv dev-db migrate downgrade api worker test openapi openapi-check lint \
	frontend-install frontend-types frontend-types-check frontend-typecheck frontend-lint frontend-test frontend-build \
	ci-backend ci-frontend ci-supply-chain ci

venv:
	cd $(BACKEND) && $(UV) sync --extra dev --frozen

dev-db:
	docker compose -f $(ROOT)/deploy/compose/compose.yaml up -d

migrate:
	cd $(BACKEND) && $(BIN)/alembic upgrade head

downgrade:
	@echo "downgrade base 会撤销本仓库已有迁移。0002 删除身份表，0001 删除平台标记表，无关表会保留。"
	cd $(BACKEND) && $(BIN)/alembic downgrade base

api:
	cd $(BACKEND) && $(BIN)/uvicorn app.main:app --host $${OPSPULSE_API_HOST:-127.0.0.1} --port $${OPSPULSE_API_PORT:-8000}

worker:
	cd $(BACKEND) && $(BIN)/python -m app.worker

test:
	cd $(BACKEND) && OPSPULSE_APP_ENV=test $(BIN)/pytest -v

openapi:
	cd $(BACKEND) && $(BIN)/python scripts/export_openapi.py

openapi-check:
	cd $(BACKEND) && $(BIN)/python scripts/export_openapi.py --check

lint:
	cd $(BACKEND) && $(BIN)/ruff check app tests scripts migrations
	cd $(BACKEND) && $(BIN)/ruff format --check app tests scripts migrations

frontend-install:
	cd $(FRONTEND) && $(NPM) ci

frontend-types:
	cd $(FRONTEND) && $(NPM) run generate:types

frontend-types-check:
	cd $(FRONTEND) && $(NPM) run check:types

frontend-typecheck:
	cd $(FRONTEND) && $(NPM) run typecheck

frontend-lint:
	cd $(FRONTEND) && $(NPM) run lint

frontend-test:
	cd $(FRONTEND) && $(NPM) test

frontend-build:
	cd $(FRONTEND) && $(NPM) run typecheck
	cd $(FRONTEND) && $(NPM) run build
	cd $(FRONTEND) && $(NPM) run check:dist

ci-backend: venv
	cd $(BACKEND) && OPSPULSE_APP_ENV=test $(BIN)/python scripts/ci_migrate_cycle.py
	$(MAKE) lint
	$(MAKE) test
	$(MAKE) openapi-check

ci-frontend: frontend-install
	$(MAKE) frontend-typecheck
	$(MAKE) frontend-lint
	$(MAKE) frontend-types-check
	$(MAKE) frontend-test
	cd $(FRONTEND) && $(NPM) run build
	cd $(FRONTEND) && $(NPM) run check:dist

ci-supply-chain: venv frontend-install
	cd $(BACKEND) && $(BIN)/python scripts/scan_secrets.py --self-test
	cd $(BACKEND) && $(BIN)/python scripts/check_python_audit.py
	cd $(BACKEND) && $(BIN)/python scripts/check_python_licenses.py --self-test
	cd $(FRONTEND) && $(NPM) run check:audit
	cd $(FRONTEND) && $(NPM) run check:licenses

ci: ci-backend ci-frontend ci-supply-chain

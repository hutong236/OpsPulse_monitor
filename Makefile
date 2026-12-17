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
	frontend-install frontend-types frontend-types-check frontend-typecheck frontend-lint frontend-test frontend-build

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

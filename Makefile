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

.PHONY: venv dev-db migrate downgrade api worker test openapi openapi-check lint

venv:
	cd $(BACKEND) && $(UV) sync --extra dev --frozen

dev-db:
	docker compose -f $(ROOT)/deploy/compose/compose.yaml up -d

migrate:
	cd $(BACKEND) && $(BIN)/alembic upgrade head

downgrade:
	@echo "downgrade base 只撤销本仓库已有迁移。当前仅 0001，不会删除无关业务表。"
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

SHELL := /bin/bash
.ONESHELL:

-include .env
export

PROJECT_ROOT := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
VENV_DIR ?= .venv
PYTHON ?= $(VENV_DIR)/bin/python3
PIP ?= $(VENV_DIR)/bin/pip
UVICORN ?= $(VENV_DIR)/bin/uvicorn

API_PORT ?= 8000
API_URL ?= http://localhost:$(API_PORT)
API_KEY ?= $(word 1,$(subst ,, ,$(YOUTUBE_API_KEYS)))

TENANT_ID ?= my-workspace
CHANNEL_NAME ?= PBS Space Time
CHANNEL_URL ?= https://www.youtube.com/@pbsspacetime
CHANNEL_PRIORITY ?= 8

.PHONY: help bootstrap venv deps dev test docker tenant channel run

help:
	@echo "Targets:"
	@echo "  make bootstrap  - run scripts/bootstrap.sh"
	@echo "  make dev        - start the API locally"
	@echo "  make test       - run pytest"
	@echo "  make docker     - start with docker compose"
	@echo "  make tenant     - create a tenant (TENANT_ID)"
	@echo "  make channel    - add a channel (CHANNEL_NAME/URL)"
	@echo "  make run        - trigger pipeline run"

bootstrap:
	@bash scripts/bootstrap.sh --interactive

venv:
	@if [ ! -d "$(VENV_DIR)" ]; then \
		if command -v python3.11 >/dev/null 2>&1; then \
			python3.11 -m venv "$(VENV_DIR)"; \
		else \
			python3 -m venv "$(VENV_DIR)"; \
		fi; \
	fi

deps: venv
	@$(PIP) install -r requirements.txt

dev: deps
	@$(UVICORN) src.youtube_intelligence.api.main:app --host 0.0.0.0 --port $(API_PORT)

test: deps
	@$(PYTHON) -m pytest

docker:
	@docker compose up -d

tenant:
	@curl -s -X POST $(API_URL)/api/v1/tenants \
		-H "Content-Type: application/json" \
		-H "X-API-Key: $(API_KEY)" \
		-d '{"tenant_id":"$(TENANT_ID)"}' | python3 -m json.tool

channel:
	@curl -s -X POST $(API_URL)/api/v1/tenants/$(TENANT_ID)/channels \
		-H "Content-Type: application/json" \
		-H "X-API-Key: $(API_KEY)" \
		-d '{"name":"$(CHANNEL_NAME)","url":"$(CHANNEL_URL)","priority":$(CHANNEL_PRIORITY)}' | python3 -m json.tool

run:
	@curl -s -X POST $(API_URL)/api/v1/tenants/$(TENANT_ID)/pipeline/run \
		-H "X-API-Key: $(API_KEY)" | python3 -m json.tool

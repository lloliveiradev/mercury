# mercury: root Makefile
#
# Conventions:
#   - Every public target has a `## comment`, shown by `make help`.
#   - Only targets that work today are listed. Targets for the pipelines, the
#     local stack and the report are added by the phase that creates them
#     (see docs/specs/README.md).
SHELL := /usr/bin/env bash
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := help

C_RST := \033[0m
C_BLD := \033[1m
C_CYN := \033[36m

UV := uv run
UV_ENV := $(UV) --env-file .env
PYTHON := $(UV_ENV) python
ALEMBIC := $(UV) --env-file ../../.env alembic -c alembic.ini
DBT := $(UV) --env-file ../../../.env dbt
TF := terraform -chdir=infra/terraform
PIPELINES := apps/pipelines

CHECK_DOCKER := command -v docker >/dev/null || { echo "docker not found. Install docker first."; exit 1; }
CHECK_UV := command -v uv >/dev/null 2>&1 || { echo "uv not found. Install uv first."; exit 1; }
CHECK_PNPM := command -v pnpm >/dev/null 2>&1 || { echo "pnpm not found. Install pnpm first."; exit 1; }
CHECK_HOOKS := command -v lefthook >/dev/null 2>&1 || { echo "lefthook not found. Install lefthook first."; exit 1; }
CHECK_TF := command -v terraform >/dev/null 2>&1 || { echo "terraform not found. Install terraform first."; exit 1; }

##@ General
.PHONY: help
help: ## Show this help
	@awk 'BEGIN {FS = ":.*##"; printf "\nUsage: $(C_BLD)make$(C_RST) $(C_CYN)<target>$(C_RST)\n"} \
		/^[a-zA-Z_0-9\/-]+:.*?##/ { printf "  $(C_CYN)%-22s$(C_RST) %s\n", $$1, $$2 } \
		/^##@/ { printf "\n$(C_BLD)%s$(C_RST)\n", substr($$0, 5) }' $(MAKEFILE_LIST)

.PHONY: bootstrap
bootstrap: ## First-time local setup (env, deps, stack, migrations)
	@$(CHECK_DOCKER)
	@$(CHECK_UV)
	@$(CHECK_PNPM)
	@test -f .env || cp .env.example .env || { echo "❌ Failed to copy .env.example to .env"; exit 1; }
	@for var in $$(cat .env.example | grep -v "^#" | cut -d "=" -f 1); do \
		if ! grep -q "^$$var=" .env; then \
			echo "❌ Missing variable: $$var in .env" && exit 1; \
		fi; \
	done;
	@echo "> Initializing local stack"
	@uv sync --all-packages && echo "✅ Installed Python dependencies"
	@pnpm install --frozen-lockfile && echo "✅ Installed Node packages"
	@if [ -z "$$CI" ]; then \
		$(CHECK_HOOKS) && lefthook install || echo "✅ Git hooks already installed"; \
	fi;
	@make up && echo "✅ Started Containers"
	@$(PYTHON) -m tools.stack.create_bucket && echo "✅ Created S3 bucket"
	@make migrate && echo "✅ Applied migrations"


##@ Hygiene
.PHONY: install-hooks
install-hooks: ## Install git hooks (lefthook)
	@$(CHECK_HOOKS)
	lefthook install

.PHONY: uninstall-hooks
uninstall-hooks: ## Remove git hooks
	@command -v lefthook >/dev/null && lefthook uninstall || true

.PHONY: scan-secrets
scan-secrets: ## Scan the working tree and the history for secrets (gitleaks)
	@command -v gitleaks >/dev/null || { echo "gitleaks not found. Install gitleaks first."; exit 1; }
	gitleaks detect --redact --verbose

.PHONY: docs-check
docs-check: ## Check Markdown, YAML and JSON formatting (Prettier)
	@$(CHECK_PNPM)
	pnpm exec prettier --check "**/*.{md,yml,yaml,json}"

.PHONY: docs-fmt
docs-fmt: ## Format Markdown, YAML and JSON (Prettier)
	@$(CHECK_PNPM)
	pnpm exec prettier --write "**/*.{md,yml,yaml,json}"

.PHONY: lint
lint: ## Run linting (Ruff)
	@$(CHECK_UV)
	$(UV) ruff check .
	$(UV) ruff format --check .

.PHONY: typecheck
typecheck: ## Run type checking (Pyright)
	@$(CHECK_UV)
	$(UV) pyright

.PHONY: validate
validate: lint typecheck test-unit docs-check scan-secrets ## Validate the project (lint, types, unit tests, docs, secrets)
	@echo "Project validated successfully."


##@ Test
.PHONY: test-unit
test-unit: ## Run unit tests
	@$(CHECK_UV)
	@cd $(PIPELINES)/dbt && $(DBT) parse
	$(UV) pytest -m "not integration"

.PHONY: test-integration
test-integration: ## Run integration tests
	@$(CHECK_UV)
	@cd $(PIPELINES)/dbt && $(DBT) parse
	$(UV_ENV) pytest -m integration

.PHONY: test
test: ## Run all tests
	@$(CHECK_UV)
	@cd $(PIPELINES)/dbt && $(DBT) parse
	$(UV_ENV) pytest


##@ Local stack
export PIPELINES_IMAGE_TAG ?= $(shell git describe --always --dirty)
# The default provenance attestation carries a timestamp. On the containerd image store the
# image id then changes on every build, and `up --build` recreated unchanged containers.
export BUILDX_NO_DEFAULT_ATTESTATIONS := 1
COMPOSE := docker compose --env-file .env -f infra/docker/compose.yaml

.PHONY: up
up: ## Start the local stack
	@$(CHECK_DOCKER)
	@test -f .env || { echo ".env not found. Copy .env.example to .env."; exit 1; }
	$(COMPOSE) up -d postgres --build --wait
	@set -a && . ./.env && set +a && \
		if ! $(COMPOSE) exec -T postgres psql -v ON_ERROR_STOP=1 \
			-U "$$POSTGRES_USER" -d "$$POSTGRES_DB" -tAc \
			"SELECT 1 FROM pg_database WHERE datname = '$$DAGSTER_POSTGRES_DB'" | grep -q 1; then \
			$(COMPOSE) exec -T postgres psql -v ON_ERROR_STOP=1 \
				-U "$$POSTGRES_USER" -d "$$POSTGRES_DB" \
				-c "CREATE DATABASE \"$$DAGSTER_POSTGRES_DB\" WITH OWNER \"$$POSTGRES_USER\";"; \
		fi
	$(COMPOSE) up --build --wait

.PHONY: down
down: ## Stop the local stack
	@$(CHECK_DOCKER)
	$(COMPOSE) down

.PHONY: restart
restart: down up ## Restart the local stack

.PHONY: clean
clean: ## Remove the local stack and its volumes
	@$(CHECK_DOCKER)
	$(COMPOSE) down -v


##@ Database
.PHONY: migrate
migrate: ## Apply pending Postgres migrations and ClickHouse DDLs
	@$(CHECK_UV)
	@echo "1. Applying Postgres migrations:"
	@echo "Last database revision:"
	@cd $(PIPELINES) && $(ALEMBIC) heads
	@cd $(PIPELINES) && $(ALEMBIC) upgrade head
	@echo "Current database revision:"
	@cd $(PIPELINES) && $(ALEMBIC) heads
	@echo "2. Applying Clickhouse DDLs:"
	@$(PYTHON) -m mercury.clickhouse.apply_ddl
	@echo "✅ Applied all migrations and DDLs"


##@ Pipelines
.PHONY: materialize
materialize: ## Materialize pipeline assets
	@$(CHECK_UV)
	@$(PYTHON) -m tools.stack.materialize


##@ Report
.PHONY: report-build
report-build: ## Build the static report
	@$(CHECK_UV)
	@$(CHECK_PNPM)
	@$(UV) python -m tools.stack.write_report_fixture
	@rm -rf apps/web/out
	@pnpm --filter web build
	@$(UV) python -m tools.stack.check_report


##@ Infrastructure
.PHONY: tf-validate
tf-validate: ## Validate the Terraform code
	@$(CHECK_TF)
	$(TF) fmt -check -recursive
	$(TF) init -backend=false -input=false -lockfile=readonly
	$(TF) validate

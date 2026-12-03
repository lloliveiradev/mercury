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

##@ General
.PHONY: help
help: ## Show this help
	@awk 'BEGIN {FS = ":.*##"; printf "\nUsage: $(C_BLD)make$(C_RST) $(C_CYN)<target>$(C_RST)\n"} \
		/^[a-zA-Z_0-9\/-]+:.*?##/ { printf "  $(C_CYN)%-22s$(C_RST) %s\n", $$1, $$2 } \
		/^##@/ { printf "\n$(C_BLD)%s$(C_RST)\n", substr($$0, 5) }' $(MAKEFILE_LIST)


##@ Hygiene
.PHONY: install-hooks
install-hooks: ## Install git hooks (lefthook)
	@command -v lefthook >/dev/null || { echo "lefthook not found. Install lefthook first."; exit 1; }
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
	@command -v pnpm >/dev/null || { echo "pnpm not found. Install pnpm first."; exit 1; }
	pnpm exec prettier --check "**/*.{md,yml,yaml,json}"

.PHONY: docs-fmt
docs-fmt: ## Format Markdown, YAML and JSON (Prettier)
	@command -v pnpm >/dev/null || { echo "pnpm not found. Install pnpm first."; exit 1; }
	pnpm exec prettier --write "**/*.{md,yml,yaml,json}"

.PHONY: lint
lint: ## Run linting (Ruff)
	@command -v uv >/dev/null 2>&1 || { echo "uv not found. Install uv first."; exit 1; }
	uv run ruff check .
	uv run ruff format --check .

.PHONY: typecheck
typecheck: ## Run type checking (Pyright)
	@command -v uv >/dev/null 2>&1 || { echo "uv not found. Install uv first."; exit 1; }
	uv run pyright

.PHONY: test-unit
test-unit: ## Run unit tests
	@command -v uv >/dev/null 2>&1 || { echo "uv not found. Install uv first."; exit 1; }
	uv run pytest -m "not integration"

.PHONY: test-integration
test-integration: ## Run integration tests
	@command -v uv >/dev/null 2>&1 || { echo "uv not found. Install uv first."; exit 1; }
	uv run pytest -m integration

.PHONY: validate ## Validate the project, only these targets for now (phase 1)
validate: lint typecheck test-unit docs-check scan-secrets
	@echo "Project validated successfully."


##@ Containers
COMPOSE := docker compose --env-file .env -f infra/docker/compose.yaml

.PHONY: up
up: ## Start the local stack
	@command -v docker >/dev/null || { echo "docker not found. Install docker first."; exit 1; }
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
	@command -v docker >/dev/null || { echo "docker not found. Install docker first."; exit 1; }
	$(COMPOSE) down

.PHONY: restart ## Restart the local stack
restart: down up

.PHONY: clean
clean: ## Clean the local stack
	@command -v docker >/dev/null || { echo "docker not found. Install docker first."; exit 1; }
	$(COMPOSE) down -v
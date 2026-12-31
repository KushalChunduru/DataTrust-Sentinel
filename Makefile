.PHONY: help up down migrate seed test lint fmt logs ps

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-15s\033[0m %s\n", $$1, $$2}'

up: ## Start all services
	docker compose up -d --build

down: ## Stop all services
	docker compose down

migrate: ## Run Alembic migrations
	cd backend && alembic upgrade head

seed: ## Seed the default organization
	@echo "Default organization is created by migration 001"

test: ## Run pytest
	cd backend && python -m pytest tests/ -v

lint: ## Run ruff linter
	cd backend && python -m ruff check .

fmt: ## Format code with ruff
	cd backend && python -m ruff format .

logs: ## Tail docker compose logs
	docker compose logs -f

ps: ## Show running services
	docker compose ps

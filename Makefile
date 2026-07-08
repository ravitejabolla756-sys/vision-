COMPOSE ?= docker compose
UV ?= uv
NPM ?= npm

.PHONY: setup dev stop restart logs test lint format typecheck build clean

setup:
	$(UV) sync --locked --directory backend
	$(UV) sync --locked --directory edge-agent
	cd frontend && $(NPM) install

dev:
	$(COMPOSE) up --build

stop:
	$(COMPOSE) down

restart:
	$(COMPOSE) down
	$(COMPOSE) up --build

logs:
	$(COMPOSE) logs -f

test:
	$(UV) run --directory backend pytest
	$(UV) run --directory edge-agent pytest
	cd frontend && $(NPM) test -- --run

lint:
	$(UV) run --directory backend ruff check .
	$(UV) run --directory edge-agent ruff check .
	cd frontend && $(NPM) run lint

format:
	$(UV) run --directory backend ruff format .
	$(UV) run --directory edge-agent ruff format .
	cd frontend && $(NPM) run format

typecheck:
	$(UV) run --directory backend mypy app tests
	$(UV) run --directory edge-agent mypy src tests
	cd frontend && $(NPM) run typecheck

build:
	$(COMPOSE) build
	cd frontend && $(NPM) run build

clean:
	$(COMPOSE) down -v --remove-orphans
	cd frontend && $(NPM) run clean


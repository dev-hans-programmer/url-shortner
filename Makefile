.PHONY: install dev test lint format-check format typecheck check migrate migration docker-up docker-down audit

install:
	uv sync

dev:
	uv run uvicorn app.main:create_app --factory --reload --no-access-log

test:
	uv run pytest

lint:
	uv run ruff check .

format-check:
	uv run ruff format --check .

format:
	uv run ruff format .

typecheck:
	uv run mypy app tests

check: lint format-check typecheck test

migrate:
	uv run alembic upgrade head

migration:
	@test -n "$(message)" || (echo 'Usage: make migration message="description"'; exit 1)
	uv run alembic revision --autogenerate -m "$(message)"

docker-up:
	docker compose up --build -d

docker-down:
	docker compose down

audit:
	uv export --no-dev --no-emit-project --format requirements-txt -o /tmp/url-shortner-requirements.txt
	uv run pip-audit --disable-pip --no-deps -r /tmp/url-shortner-requirements.txt

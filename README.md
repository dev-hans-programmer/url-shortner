# URL Shortener

Create and list owned short URLs, redirect visitors, count redirects, and expire links. The service uses Python 3.13, FastAPI, and PostgreSQL. Install uv, Make, and Docker Compose for the local workflow.

## Run locally

1. Copy `.env.example` to `.env`. Set `LOCAL_POSTGRES_PASSWORD` to a random hexadecimal value (for example, generate one with `openssl rand -hex 24`). Set `URL_SHORTNER_BEARER_TOKENS` to a JSON object mapping a stable owner UUID to a separately generated random hexadecimal token of at least 32 characters. Do not commit `.env`.
2. Run `make docker-up`. Compose starts PostgreSQL, runs Alembic as a separate job, then starts the API on port 8000.
3. Check `curl -fsS http://127.0.0.1:8000/health/ready` and open `http://127.0.0.1:8000/docs`.

For host development, set `URL_SHORTNER_DATABASE_URL` to the `postgresql+asyncpg` DSN for your local database, then run `make install migrate dev`. Settings and their defaults are listed in `.env.example`; process environment overrides dotenv. With no DSN, development and testing expose operations endpoints only. Staging and production require credentials and a database and disable Swagger, ReDoc, and OpenAPI endpoints.

## API smoke check

Use the value of a provisioned bearer token as `$TOKEN`. Create a link:

```sh
curl -fsS http://127.0.0.1:8000/api/v1/short-urls \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name":"Example","original_url":"https://example.org/"}'
```

Use the returned `code` in `GET /api/v1/r/{code}`. Do not follow the redirect when verifying its `302` and `Location` headers. Authenticated `GET /api/v1/click-counts` shows the tracked count keyed by `short_url_id`. Authenticated `PUT /api/v1/short-urls/{id}/expiry` returns `204`; subsequent redirects return `404`, and the count remains available. Authenticated `GET /api/v1/short-urls` shows your links, including expired ones. All management requests require the bearer header. List endpoints accept `limit` and the `after` value from `X-Next-Cursor`.

`POST /api/v1/url-shortening-thats` creates a group from `name`; its GET lists owned groups. Supply `group_id` at link creation to associate the link with a group you own. Supply a future timezone-aware `expires_at` to schedule expiry. `POST /api/v1/click-counts` is an alternate link creation endpoint that returns the initial zero counter, not a visit-recording endpoint.

## Verification and deployment

Run `make check` for linting, format checks, typing and tests. Set `URL_SHORTNER_TEST_DATABASE_URL` to a migrated disposable database to enable integration tests. Generate migrations with `make migration message='describe change'`, review the generated revision, and apply with `make migrate`. Use `make audit` for runtime dependency checks and `uv run pre-commit install` to enable local hooks. This task's allowed paths exclude `uv.lock`; resolution remains unlocked until a repository-level change commits the generated lock and updates CI and Docker to enforce it.

Deploy migrations once before rolling out API replicas; readiness checks connectivity, not the database revision. Run one worker per replica, budget connections as replicas times pool size, and keep the database and metrics endpoint on internal networks. Put the public API behind TLS and rate limits. Pass secrets at runtime and rotate credentials with a coordinated rollout. Use `/health/live` for process restarts and `/health/ready` for traffic admission. If readiness fails, check network access, credentials, and connection limits. If liveness succeeds but link operations fail, verify `alembic current` against the deployment revision.

See [architecture and operations](docs/architecture.md) for transaction semantics, authentication, logging, metrics and tracing.

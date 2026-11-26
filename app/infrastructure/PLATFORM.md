# Platform integration

The task's allowed paths exclude the existing composition root, project manifest, and `.env.example`. The platform is therefore exposed as an installer and adapters; the existing application factory and its liveness behavior are unchanged. The delivery task must declare and lock the platform dependencies, document the environment variables in `.env.example`, and wire these adapters into `app.main`. Until then, install the additional dependencies with `uv pip install -r app/infrastructure/requirements-platform.txt` after syncing the base environment.

| Environment variable | Default | Purpose |
| --- | --- | --- |
| `URL_SHORTNER_DATABASE_URL` | Unset | Secret single-host `postgresql+asyncpg` URL. Required to construct the database adapter and run online migrations. |
| `URL_SHORTNER_DATABASE_POOL_SIZE` | `5` | Maximum pooled connections per process, with no overflow. |
| `URL_SHORTNER_DATABASE_TIMEOUT_SECONDS` | `5` | Connection, pool acquisition and driver command timeout. |
| `URL_SHORTNER_READINESS_TIMEOUT_SECONDS` | `2` | Overall dependency probe budget. |

Run `uv run --no-sync alembic upgrade head` as a separate deployment operation, not from each server process. `alembic upgrade head --sql` produces offline SQL without credentials. Readiness checks database connectivity; it does not replace the migration deployment gate.

At composition, build the engine, create `Database(engine, settings.readiness_timeout_seconds)`, create one `Metrics` per app, and call `instrument_database(engine, metrics)` once. Configure a service logger with `JsonFormatter`, and pass it to `install_platform_http` along with `database.ready`, the metrics instance, and a tracer from a configured OpenTelemetry SDK provider. Use a batched exporter if exporting spans and shut down the provider and engine at lifespan shutdown. An error-reporting hook, if supplied, must be non-blocking and non-raising. Keep `/metrics` on an internal scrape surface; scrape each process or use one server process per replica.

Open one `Database.transaction()` per use case and bind repositories to its session. Create a link and its zero-valued counter in the same transaction. Use the trusted authenticated principal UUID for owner-scoped operations. Group membership is constrained to the same owner by PostgreSQL. The redirect/expiry ordering assumes PostgreSQL's default READ COMMITTED isolation; do not return a redirect before its click transaction commits. Translate persistence records to DTOs before crossing into HTTP. No Redis, workers, or outbound HTTP client is needed.

# Click tracking (AC-003)

Mount both existing link routers as described in LINK_CREATION.md and LINK_LIFECYCLE.md. No additional endpoint, cache, or worker is needed. Apply `alembic upgrade head` before enabling traffic, with legacy writers stopped. Revision `0002_backfill_click_counts` initializes missing counters without changing existing counts. New links and counters are committed together by the creation use case.

A click is one committed redirect operation, not a unique visitor or proof that a browser loaded the destination. Retries that reach the service again may count again. Missing and expired links do not increment the count. The redirect transaction serializes with expiry and uses an atomic database increment. No successful redirect is returned before its increment commits. The redirect is marked `Cache-Control: no-store` so caches do not normally bypass counting.

Read counts using authenticated `GET /api/v1/click-counts`; `short_url_id` matches the `id` from `GET /api/v1/short-urls`. The counter `id` and `created_at` stay unchanged; `updated_at` advances on increment. Expired links retain their counts. The existing `POST /api/v1/click-counts` creates a short URL and initializes its counter; it never records a visit.

For a smoke check, create a short URL, request `GET /api/v1/r/{code}` without following the redirect, and verify that its counter increased by one. Run `pytest tests/integration/test_click_tracking.py` with `URL_SHORTNER_TEST_DATABASE_URL` pointing at a migrated disposable PostgreSQL database to check concurrent increments, rollback, expiry, pagination, and owner isolation.

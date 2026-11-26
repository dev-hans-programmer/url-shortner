# Redirect and expiry

At composition, include `link_lifecycle_router(LinkLifecycle(LifecycleTransactions(database)), verify_bearer)` alongside the creation router and centralized platform handlers. Use the same trusted bearer verifier for both routers. The existing composition root is outside this task's writable paths; the router is exercised in tests using the real installer. Apply the existing `0001_links` migration before serving traffic. No additional migration is needed: it already provides `expires_at`, the unique short code, and the unique per-link counter.

- `GET /api/v1/r/{code}` is public. It returns `302` with the stored original URL in `Location` and `Cache-Control: no-store`. An unknown or expired link returns the same `404` error. The server does not fetch the destination.
- `PUT /api/v1/short-urls/{link_id}/expiry` uses the UUID from the creation or listing response and requires bearer authentication. It returns an empty `204` for an owned link, including one that has already expired. Missing and foreign-owned links return the same `404`. Expiry never extends a deadline, removes a link, or resets its counter.

Under PostgreSQL READ COMMITTED, redirect and expiry serialize on the same link row. Redirect checks the database clock after obtaining that lock and commits its click increment before returning `302`. A redirect that wins the lock may succeed immediately before expiry; a later redirect sees the expired state. No cache or background worker participates.

For a migrated test database, set `URL_SHORTNER_TEST_DATABASE_URL` to an asyncpg DSN and run `pytest tests/integration/test_link_lifecycle.py`. The test creates and removes only its own link; do not point it at production.

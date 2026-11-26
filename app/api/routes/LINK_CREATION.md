# Link creation and owner listings

At composition, construct `LinkCreation(CatalogTransactions(database))` and include `link_creation_router(service, verify_bearer)` on the FastAPI app with `install_platform_http` already configured. The async verifier must validate bearer tokens against deployment-controlled credentials and return the authenticated user's stable UUID, or `None` for rejected credentials. Do not treat token contents, request headers, or body fields as an owner UUID without verification. No permissive verifier is installed by default. The existing `app.main` and dependency manifest are outside this task's writable paths.

Run the existing Alembic `0001_links` migration before serving requests. Its composite group foreign key, unique code and counter constraints, and owner indexes already support this slice; no schema change is needed.

- `POST /api/v1/url-shortening-thats` creates an owned group from `name`.
- `POST /api/v1/short-urls` accepts `name`, `original_url`, optional `group_id`, and optional time-zone-aware future `expires_at`. It returns the short link and its public `code`. A group from another owner is indistinguishable from a missing group.
- `POST /api/v1/click-counts` accepts the same creation payload and returns the new link's initialized counter. It never takes a client-supplied count or increments clicks. The corresponding short link appears in the short URL listing with an `id` matching `short_url_id`.
- All three GETs return only the authenticated owner's rows, ascending by resource UUID. Send `limit` (default 50, maximum 100) and, on subsequent requests, `after` using the previous `X-Next-Cursor` header. The header is absent on the final page. Listings are not snapshots across requests.

Creation never fetches a destination, and no worker or cache is required. Redirect and expiry operations are outside this slice.

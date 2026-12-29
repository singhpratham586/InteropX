# Connector limits

The hosted demo supports public REST and PostgreSQL via PostgREST. The browser requests records without cookies, authorization headers or redirects. Custom endpoints must allow CORS. The Koios example uses a fixed server-side GET with a short cache. No custom URLs are fetched by the hosted server. The demo receives the public URL and sample and stores them in a signed browser snapshot. Custom samples are untrusted inputs. Test checks access and Discover refreshes the current batch. Runs use the last discovered batch. All external reads are user-triggered. All destination writes are simulated.

For direct database or authenticated HTTP connections on the local installation, use the password-enabled administrator and explicitly configure allowlisted test data only. External records are cached locally.

* REST accepts HTTPS GET for one JSON object or array on a host listed in comma-separated `INTEROPX_REST_HOSTS`. No custom ports, embedded credentials, query strings, fragments or redirects. The connection pins a validated public address and verifies the hostname. Only enable trusted hosts with all paths safe to read. An optional bearer token for data.example.org comes from `INTEROPX_REST_TOKEN_DATA_EXAMPLE_ORG`. Avoid secrets in URL paths.
* PostgreSQL requires optional `psycopg[binary]` version 3, a server-managed read-only DSN such as `INTEROPX_PG_ORDERS`, and a fixed `INTEROPX_PG_ORDERS_TABLE` such as `public.orders`. Enter only `ORDERS` in the workspace. Use a read-only role, verified TLS and a small, sanitized, nonempty table or view. Reads include column metadata, key constraints, and capped sample rows. Credentials and connection details stay on the server.

No external service is needed for the two built-in profiles. External connectivity requires separate verification in the operator's own environment.

OpenAPI accepts JSON with a GET/200 application/json response or the first component object. The parser follows shallow local references only and synthesizes representative records from examples and property types. REST endpoints mentioned in the document are never fetched.

For authenticated webhook ingestion, post a JSON action with the workspace session and fields `action="webhook"`, `id` (connector), `eventId` (unique per connector) and `record` (one object). Repeated event IDs have no effect. The schema is observed after each accepted event. The sample window retains the last configured batch of records. This is local session-based ingestion, without a public callback endpoint.

Use synthetic test fixtures. The server stores sample records in the tenant database. Avoid credentials and sensitive data even though the parser blocks common secret fields. Default limits are 200 records, 512 KiB of text (including base64), 8 levels and 80 columns. Configure `INTEROPX_ROWS` and `INTEROPX_BYTES` in the server environment.

CSV preserves leading zeros and all other text. Excel accepts base64 XLSX values in sheet1 with a header, rejects formulas and ignores formatting. Export dates as ISO text. JSON accepts an object or array of objects. Quote high-precision decimals as strings. Webhook samples follow the JSON contract.

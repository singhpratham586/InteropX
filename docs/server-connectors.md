# Connector limits

OpenAPI accepts JSON with a GET/200 application/json response or the first component object. The parser follows shallow local references only and synthesizes representative records from examples and property types. REST endpoints mentioned in the document are never fetched.

For authenticated webhook ingestion, post a JSON action with the workspace session and fields `action="webhook"`, `id` (connector), `eventId` (unique per connector) and `record` (one object). Repeated event IDs have no effect. The schema is observed after each accepted event. The sample window retains the last configured batch of records. This is local session-based ingestion, without a public callback endpoint.

Use synthetic test fixtures. The server stores sample records in the tenant database. Avoid credentials and sensitive data even though the parser blocks common secret fields. Default limits are 200 records, 512 KiB of text (including base64), 8 levels and 80 columns. Configure `INTEROPX_ROWS` and `INTEROPX_BYTES` in the server environment.

CSV preserves leading zeros and all other text. Excel accepts base64 XLSX values in sheet1 with a header, rejects formulas and ignores formatting. Export dates as ISO text. JSON accepts an object or array of objects. Quote high-precision decimals as strings. Webhook samples follow the JSON contract.

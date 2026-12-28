# HTTP API

Static resources are served only from the web root, with ordinary browser navigation permitted from external links. API access requires a loopback host and same-origin browser request metadata. Existing sessions poll for events through read transactions so active writes do not block telemetry. JSON writes require a single content length and do not accept chunked uploads.

Run `python run.py` and open http://127.0.0.1:8765/ in a modern browser. Set `INTEROPX_DB` or pass `--db` for a separate database. A clean path creates empty tables and each newly authenticated account receives both simulation profiles on first access. The HTTP service is intended for local use. Keep the default loopback binding. When running inside a container, publish only to a loopback address on the host.

See [contracts](contracts.md) for JSON endpoints and response fields. Health is available at `GET /api/health`. Use JSON POSTs with a same-origin session cookie for changes. Every response includes a correlation ID. Error bodies use `{"error":"summary"}`. The server accepts 300 API requests and 15 login attempts per IP per minute. Sign-out revokes the session. Demo accounts are not reusable after sign-out.

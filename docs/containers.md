# Run in a local container

Run `docker compose up --build` from the repository and visit [InteropX](http://127.0.0.1:8765/). The default configuration uses a named volume for SQLite. It binds only to loopback and runs the application as a non-root user. The initial build requires access to a Python base image. Run `docker compose down` to stop the service and keep data.

Compose can load an optional untracked `.env` next to the Compose file. It only forwards the password and record limits. The image runs the offline matcher and omits the optional PostgreSQL driver. Native Python reads the process environment directly. Avoid setting up external connectivity for this demonstration.

The server expects loopback host headers and same-origin HTTP. It has no production TLS termination, managed identities, distributed queue or public ingress configuration. Keep it local. Use a dedicated, backed-up data volume for evaluation. The local deployment is intentionally separate from external cloud services.

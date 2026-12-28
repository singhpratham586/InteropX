# Backend checks

Run `python -B -m unittest discover -s tests` from the repository root. Each database test uses its own temporary directory and local provider. The HTTP journey binds an ephemeral loopback port, creates isolated browser sessions, tests cross-tenant denial, replays six fault conditions, and verifies both customer destinations and a repair. It checks real persisted delivery effects including decimal strings and duplicate counts. Direct service tests additionally cover recovery, rejected requests, role restrictions, stale approvals, malicious input rejection, rollback and suspended deployments.

The external connector suite checks local input and destination restrictions without contacting a remote database or API. No verification of live credentials or production services is implied.

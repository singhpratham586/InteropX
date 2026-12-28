# Local data model

The service uses SQLite with WAL, one connection per request, foreign keys enabled and explicit transactions. Writes lock before reading so two approvals cannot race a version update. The Python migration runner applies ordered SQL files in `api/migrations/` at startup. Back up the database with SQLite's online backup interface before upgrading. Restore a backup to reverse migrations.

A user only sees workspaces through memberships. Session identifiers at rest are digests. Audit rows contain action summaries and server-generated correlation IDs. The local files are sensitive and should be stored on a private, encrypted filesystem.

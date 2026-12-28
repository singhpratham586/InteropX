# Threat model for local evaluation

The protected resources are connector samples, mapping decisions, versioned specifications, approvals, session tokens and simulated deliveries. A browser session, an imported file, external response or model output may contain incorrect or hostile data. The database owner and local operator control the server environment.

| Boundary | Control | Remaining exposure |
|---|---|---|
| Browser to server | Loopback host checks, same-origin checks, JSON-only writes, HTTP-only strict same-site cookie, request limits and content policy | Local HTTP has no TLS. Other applications on the same machine are outside this trust boundary. |
| Account to workspace | Membership and action checks, composite database references, per-workspace queries, revocation and role tests | A local administrator can perform all steps. The CLI trusts access to the database file. |
| Files and events | Bounded imports, restricted field names, duplicate event identities, structured parsers and rejected spreadsheet formulas | Data is cached locally. Field-name filtering cannot find every sensitive value. Use synthetic records. |
| External reads | Explicit admin configuration, restricted HTTPS destinations, no redirects, server-managed PostgreSQL view or table and connection settings | Only enable trusted hosts and least-privileged database credentials. These paths require live verification before use. |
| Mapping provider | Off by default, fixed destination when enabled, limited metadata, strict index validation, no tool invocation or generated executable code | Field names can disclose sensitive context. Opt-in requests may cost money. |
| Version release | Review the exact saved mapping, pass a full standard suite, approve and stage an immutable adapter, check pinned versions at execution | Replay demonstrates contract compatibility. It cannot establish every business interpretation. |
| Runtime and audit | Transactional insert-once destination identities, bounded retries, dead-letter summaries, audit trail and correlation IDs | Local administrators can modify files. Audit history is not tamper-proof or automatically archived. |

Keep runtime data under a private directory. Environment variables and the SQLite database are excluded from source control. Never supply real credentials in the record editor. For suspected exposure stop the local service, rotate affected credentials, invalidate sessions, and review the audit events. A production design needs independent access review, managed encryption at rest, a retention policy and separately protected logging.

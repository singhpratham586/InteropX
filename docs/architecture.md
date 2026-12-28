# Architecture

InteropX is a single Python service with browser modules and a SQLite database. The unit of isolation is a workspace. A customer profile supplies initial connector fixtures and mapping rules. The same interpreter and release policy handle both profiles.

```mermaid
flowchart LR
    Tour[Public tour] --> UI[Workspace]
    UI --> HTTP[Loopback JSON API]
    HTTP --> Auth[Sessions and workspace permissions]
    Auth --> Registry[Connector registry]
    Registry --> Snap[Versioned schema snapshots]
    Snap --> Rules[Mapping proposals]
    Rules --> Validate[Allowlisted transformations]
    Validate --> Review[Human mapping review]
    Review --> Draft[Immutable adapter]
    Draft --> Test[Isolated replay]
    Test --> Decision[Approval and staging]
    Decision --> Active[Active adapter]
    Active --> Run[Manual job]
    Run --> Target[Simulated target]
    Run --> Events[Execution records and audit log]
    Snap --> Diff[Drift detection]
    Diff --> Repair[Regression tested repair]
    Repair --> Review
```

## Decisions

- Serve browser-native HTML, CSS and ES modules from the Python origin. This keeps the offline application independent of package registries and avoids a separate web server. Canvas renders depth, stars and particles. SVG and DOM buttons keep relationships keyboard accessible.
- Store workspace ownership, connector versions, approvals, jobs and deliveries relationally. Keep nested fields, rule lists, test cases and adapter bodies in JSON attached to versioned rows. Composite references scope related resources. The SQL trigger rejects changes to an adapter's specification. The schema lives in [ordered migrations](../api/migrations).
- Prefer explicit service actions over autonomous agents. The model interface can suggest field indices and confidence. The application owns operation choice, contract checks, execution and transitions. Structured inference is optional. The offline matcher provides the default experience.
- Keep simulation writes inside SQLite. One durable job per batch is committed before processing. Completion, delivery identities, failures and telemetry commit together. Queued jobs are recovered on startup. The small-batch design trades scalability for a simple recovery model.
- Poll visible operational views every five seconds. The screen suspends updates while editing filters or using a dialog. A newer request supersedes an older refresh. Views use recent history and filter or paginate locally.

## Release states

```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> Validated: Standard suite passes
    Validated --> Pending: Request review
    Pending --> Rejected: Reject
    Pending --> Approved: Approve this version
    Approved --> Staged: Stage
    Staged --> Active: Activate
    Active --> Suspended: Suspend
    Suspended --> Active: Resume
    Active --> Superseded: Activate a replacement
    Superseded --> Active: Restore released version
```

Changing a saved mapping does not edit the active specification. A stale candidate cannot advance to release. Rollback restores configuration. It never removes records. A restored configuration with stale schema versions still fails the runtime check.

## Extension points

Use [connector registration](../api/connectors.py) for new input types. Preserve read-only access, bound parsing, normalize metadata and supply record fixtures. Extend validated operations in [the interpreter](../api/engine_transform.py) together with the parameter validator, operation picker, browser selector and regression tests. Use [the benchmark generator](../benchmarks/corpus.py) to add independently labelled cases.

Before any public deployment, replace the local HTTP listener, adopt managed identity, secret storage and TLS, and define retention, background processing and database operations for the intended workload. A real destination would also need independently authorized writes and a recovery policy for external effects.

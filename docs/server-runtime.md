# Local execution

The HTTP handler commits a manual job before attempting execution, then drains it inline. Startup replays queued jobs in insertion order. This uses one SQLite transaction per batch as the checkpoint. An interruption leaves either the job ready for recovery or all committed rows, execution metrics and job status. Role, pinned schemas, active version and destination write permissions are checked at run time.

Each simulated target uses insert-once semantics per primary key across adapter versions. Replays therefore produce duplicate counts, including after repair or rollback. Offline fixtures exercise two bounded retries with exponential backoff. Invalid records or failed batches go to a local dead-letter table containing row ordinals and error categories. Correct the source and issue another manual run to retry. The server returns 250 recent executions and audit records. This synchronous design is appropriate for small local batches only.

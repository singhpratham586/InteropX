# InteropX

**Different systems. One language.**

InteropX helps engineers connect two systems, review how fields line up, and test a versioned integration before anyone can release it. It runs locally and writes only to simulated destinations.

![The InteropX mapping studio showing seven field connections](web/assets/studio.png)

## Hosted demo

This branch runs the public demo with the Vercel Flask preset and Python 3.13. Set `INTEROPX_SNAPSHOT_KEY` to a randomly generated secret of at least 32 bytes in the production project settings. Leave local credentials and model settings unset. Rotating this key ends all hosted sessions.

Each guest request restores a signed snapshot in a temporary SQLite database. A secure cookie binds that snapshot to the browser for up to 24 hours. Use synthetic or nonpersonal public samples only. Guest sign-out removes the browser copy.

The hosted Mapping studio runs [potion-base-2M](https://huggingface.co/minishlab/potion-base-2M) locally in the browser. Choose **Suggest with AI** to compare field names. The server combines browser scores with rule-based checks. No model account is needed. See [license](web/models/LICENSE.txt) and [reproducible model export](tools/pack_matcher.py). Rebuild the assets with `python tools/pack_matcher.py PATH_TO_UPSTREAM_FILES` using NumPy, the pinned model weights and tokenizer. Use a new asset version for changed weights.

Choose **Try a live source** in Connectors for two keyless examples. Custom REST and PostgREST sources must be public HTTPS endpoints that permit CORS. The browser submits the public URL and returned records to the demo service. Private database connections and hosted model API calls remain disabled.

## Persistent accounts on Vercel

Connect a dedicated **private** Vercel Blob store and set `INTEROPX_ACCOUNT_KEY` in production using the output of `cryptography.fernet.Fernet.generate_key()`. This is a long-lived data encryption key. Back it up separately and never change it without a data migration. The store token and encryption key belong only on the server. The deployment uses Vercel Blob API v13 for uncached reads and conditional writes.

Create a username and password from the hosted dashboard. The server stores an Argon2id password hash and revocable 24-hour sessions in a separate encrypted SQLite database for each account. Each mutation commits a complete database image using the prior ETag. An out-of-date tab must reload. Sign-out retains saved data and revokes that session. Session details offers permanent removal with password confirmation. There is no email recovery.

In Deployments, activate a reviewed, tested and approved adapter. **Write to database** publishes to the account's private `production_records` table. The backend verifies the approved inputs, transformations, schema versions and outputs before inserting. An existing key with different output cancels the batch. Exact retries are skipped. Source endpoints and simulated destinations are never modified.

This is intended for low-volume, noncommercial use. A stored database is limited to 12 MiB before compression and 3 MiB encrypted. Every saved action uses a storage operation. [Vercel Hobby quotas](https://vercel.com/docs/vercel-blob/usage-and-pricing) are shared. There is no automatic backup or high-availability guarantee. Request throttling runs per function instance. Do not store sensitive business data.

## External Neon destination

The hosted **Send to Neon** action is available to signed-in users with an active, approved adapter and matching standard test evidence. It sends only server-recomputed, validated rows to the operator-managed Postgres table `interopx.records`. Personal information and secrets do not belong in this demonstration. External deliveries remain in Neon after account deletion.

To configure a fresh deployment, apply [db/neon.sql](db/neon.sql) in one owner transaction in a dedicated database named `interopx`. Set a random password for `interopx_writer` separately. Only the pooled connection URI for this restricted role belongs in the production secret `INTEROPX_NEON_DSN`. Leave it unset to hide the action. The server requires TLS hostname verification and channel binding. The role can execute the publication function and cannot read or edit the tables directly.

The app stores a confirmed batch ID before connecting. The PostgreSQL function commits the insert and receipt together, isolating records by account, workspace, destination template and primary key. After an interrupted response, reload and resend the same approved batch to reconcile the receipt. Exact repeats are safe. Changed values at an existing key cancel the transaction. Limits per account are 2,000 rows, 250 batches and 4 MiB of stored payloads. The [Neon Free plan](https://neon.com/pricing) also limits project usage. The simulation and account database actions send nothing to Neon.

## Open the local workspace

Use Python 3.11 or newer. The default application has no package installation, API key, cloud account or frontend build step.

On Windows, open **Start InteropX.cmd**. From a terminal in the repository, run the following instead.

```sh
python run.py --open
```

The launcher opens the [product tour](http://127.0.0.1:8765/). Visit the [field guide](http://127.0.0.1:8765/docs.html) or [workspace](http://127.0.0.1:8765/app). Leave the server window open. Press Ctrl+C to stop. Use `--port 8770` to choose another port. Open the site through the server so the browser can load modules and the API.

A new browser gets a private demo session with two synthetic customers. The session expires after one day and cannot be recovered after sign-out. Set `INTEROPX_PASSWORD` in the server process environment before starting for a persistent local administrator named `admin`. Native Python does not load a .env file automatically. See [authentication and roles](docs/server-access.md) for separate engineer, approver, operator, auditor and viewer accounts. Use synthetic data only.

## Rehearse a release

1. Open **Mapping studio** in Retail Enterprise. Inspect the conversion from an integer customer ID to text. Select a field on each side or drag a connection. Select the operation to edit it. Save changes.
2. Open **Transformations**, then run a preview. Check the mapped date and the exact rupee amount.
3. Select **Adapters**, review the rules, and choose **Review & generate**. The draft pins both schema versions.
4. Run **Standard validation** in **Test sandbox**. Request approval. Review the same adapter, approve, stage and activate it in **Deployments**. The demo administrator can perform each step.
5. Choose **Run transfer**. Inspect the six writes in **Monitoring**. Run it again to see all six duplicates blocked.
6. In **Schema drift**, simulate a rename. Inspect the impact of replacing `customer_id` with `client_identifier`. Propose a repair and inspect its regression tests. Accepting it saves a new mapping. Repeat the review, test and release steps to activate the repair.
7. Switch to **Financial Services** to try transaction IDs, decimal amounts and UTC conversion in an independent workspace. Open the setup guide to create a new workspace from either profile.

Use **Ctrl+K** or **Command+K** to search. The public tour's **Motion** control also switches off the custom cursor. Touch devices and reduced-motion users keep the native pointer.

## Measured evaluation

The local matcher uses field names, metadata and transformation compatibility. The optional structured model provider is off by default. The following results come from the synthetic offline corpus, including cases where the correct answer is to decline a match.

| Strategy | Correct decisions | Correct conversions |
|---|---:|---:|
| Exact names | 48 / 120 | 18 / 80 |
| Fuzzy matching | 61 / 120 | 54 / 80 |
| Local semantic rules | 97 / 120 | 77 / 80 |
| Local rules with validation | 117 / 120 | 77 / 80 |

The drift suite classified 60 of 60 changes correctly and left all six unchanged controls clear. The validated matcher missed three unfamiliar synonyms. Templates repeat and the development team knows the vocabulary. These measurements apply to this corpus only. No external model was benchmarked. See [methodology](benchmarks/README.md) and [raw results](benchmarks/results.json).

## Verify and explore

```sh
python -B -m unittest discover -s tests
python -B -m benchmarks.run
```

- [Browser tests and CI](docs/testing.md) and [local containers](docs/containers.md)
- [Architecture, design choices and boundaries](docs/architecture.md) and [threat model](docs/threat-model.md)
- [HTTP API](docs/contracts.md), [connectors and import formats](docs/server-connectors.md), [engine and model configuration](docs/engine.md)
- [Customer fixtures](docs/server-fixtures.md), [workspace controls](docs/workspace.md), [release policy](docs/server-approvals.md), [runtime and recovery](docs/server-runtime.md)
- [Visual direction and artwork prompt](docs/design.md)

## Distribution

Run `python tools/preview.py InteropX-preview.html` to generate a self-contained offline product tour. Its launch links explain how to start the full local application. The offline preview has no database. The local repository contains the complete development history. If using the distributed ZIP, extract it first. To recover history from the accompanying Git bundle, run `git clone InteropX-history.bundle interopx-with-history` in the extracted directory.

## Operating limits

For local evaluation, startup migrates SQLite and first sign-in seeds each profile. A workspace has one selected system pair and one active adapter. Direct server-side HTTPS and PostgreSQL reads on the local installation require administrator configuration. All destination writes are simulated. Schema comparison runs on discovery and accepted events. Batch execution runs inline with a checkpoint.

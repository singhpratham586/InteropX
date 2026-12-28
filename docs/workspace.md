# Workspace controls

The application uses browser modules served from the same origin as the API. Open `/app` with JavaScript enabled. The public introduction is always available from the InteropX wordmark.

The shared UI library uses a small set of hand-drawn SVG icons. Icons are decorative alongside text and have accessible names when used as controls. Keep values from external documents and the API escaped at the point where they enter HTML templates.

## Navigation and access

Open the workspace selector in the sidebar to create a retail or financial-services workspace. The setup guide links directly to the integration steps. Use Ctrl+K or Command+K to search pages, connectors, mapped fields and execution IDs. Select a result with Enter, or use the arrow keys to move through results. Escape dismisses a dialog.

A demo account stays tied to its session cookie. Ending the session loses access to that demo. A password-protected local installation presents a sign-in screen instead. The server enforces authorization on every action.

## Mapping studio

Drag an input field onto a target, or select the input then the output using keyboard or pointer. Select the operation between them to inspect its reason and confidence, edit its parameters or remove it. Changes remain in the tab until you save. Saving runs server validation and stores a new revision. History compares the current mapping against earlier revisions. Changing systems or requesting new suggestions replaces an unsaved draft.

## Review and generate

Transformations previews an editable JSON input against the draft. Use Run preview after typing. Review the rules on Adapters and choose Review & generate, then confirm. A generated specification is immutable and downloadable from version history.

## Testing and activation

Select an adapter in Test sandbox, run Standard validation and inspect the assertions. The other scenarios inject failures or replay an editable batch. Open Deployments to request approval. Review the exact specification before approving. Stage, activate and choose Run transfer to write to the simulated target. Suspend pauses a version. Rollback restores an earlier configuration and leaves existing target records in place.

## Operations

The command centre displays the selected mapping and stored activity. Reliability divides transferred records by transferred and failed records, excluding blocked duplicates. Metrics use the run history returned for this workspace. The most recent 30 runs appear in the volume chart. Click a bar to inspect its execution. Monitoring and Audit log provide filtering, search and paged event details.

Operational views poll every five seconds while the tab is visible and the user is outside a dialog or filter. A newer action supersedes any outstanding refresh.

## Changes and evaluation

Use Schema drift to simulate a field rename on a simulated source. Review affected versions, select Propose repair and inspect its regression cases. Accepting a passing proposal creates a mapping revision. The prior adapter stays in place until its replacement passes through the deployment workflow.

Evaluation lab runs the local synthetic dataset and stores measured results for this workspace. It reports coverage, failures and timing independently of live adapter traffic.

## Import and inspect

Use Add connector for CSV, Excel, JSON, OpenAPI JSON, webhook or simulated sources. External reads require local admin sign-in and server configuration. A selected file takes precedence over pasted text. Choose Manage to view example rows, simulate offline status, inspect delivered records or submit a webhook with a unique event ID.

Schema discovery compares any two systems or snapshots. Select a field to inspect constraints and metadata. Mapping studio › Change systems selects which source and simulated target receive a new mapping proposal.

## Browser regression checks

With Playwright and Chromium installed, start a fresh demo server and run `node tests/workspace.cjs` in a second shell. Override `PORT` for another loopback port and `PW_BROWSER` to choose a local Chromium executable. The test creates disposable simulated workspaces. It checks phone and tablet layouts for every route, credential-free connector setup, duplicate webhook suppression, keyboard search, mapping edits and creation of a second customer workspace.

## Exact values in editors

JSON editors reject unsafe integers, underflow and high-precision decimals before parsing. Quote long identifiers or currency amounts when entering exact values. The server independently validates imports and transformation results.

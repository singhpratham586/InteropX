# Release policy

Only a successful, full, unmodified sandbox test moves a draft to validated. Exploratory replay and simulated faults never grant validation. Request review, approve the specific adapter and test evidence, stage, then activate. A rejection is terminal for that version. A newer mapping blocks approval, staging or activation of an older configuration. Approval cannot transfer to another version.

Activation supersedes the prior configuration. Suspension halts new runs. Rollback selects a previously released version with successful test evidence and human approval. It restores configuration only. Data remains in the simulated destination, and runs remain blocked if its pinned schema no longer matches. A subsequent successful full test on an already approved adapter requires new approval evidence, so generate a fresh version before staging again.

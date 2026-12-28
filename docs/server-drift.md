# Drift rehearsal

After deploying the retail mapping, simulate a rename. The source fixture now emits `client_identifier`. A new snapshot and a change record identify affected adapter versions, rules and deployment states. The old adapter stays active but the runtime rejects attempts to use mismatched snapshots. Generate a repair proposal, inspect its replay results, and accept it as a new mapping. Generate, test, request approval, approve, stage and activate the new adapter. Run it again. The second transfer reports six duplicates if the original version already delivered all six records.

Discovery compares snapshots on refresh or incoming events. It does not poll external endpoints. The repair view focuses on the latest unaddressed change to the selected source. Repeated or ambiguous changes may require manual remapping. Historical drift and repair activity remains in the audit log.

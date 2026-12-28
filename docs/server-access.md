# Local authentication and membership

Each new browser receives an isolated demo account. Sessions expire after one day. Clearing the cookie, signing out or waiting for expiry ends access to the demo account. Set `INTEROPX_PASSWORD` in the native server environment before startup to enable a persistent local administrator named `admin`. Supply a unique passphrase through a private environment. Keep the server on loopback.

## Separate operators

Use native password mode for team-role rehearsals. Set a second secret such as `INTEROPX_PASSWORD_ALICE` for the server and sign in as admin once to create workspaces. In another shell with the same database and password-mode configuration, run the following as the database owner. Substitute an actual workspace ID from the first command.

```sh
python -m api.members list
python -m api.members grant alice WORKSPACE_ID Approver
python -m api.members grant bob WORKSPACE_ID "Integration Engineer"
python -m api.members grant pat WORKSPACE_ID Operator
python -m api.members revoke pat WORKSPACE_ID
```

Use lowercase login names. The server reads the corresponding uppercase environment variable, for example `INTEROPX_PASSWORD_BOB`. A grant gives access only to that workspace. Each grant or revocation replaces the membership, invalidates the member's sessions and records an audit event. A member with no grants cannot sign in. The CLI trusts the local database owner and never accepts passwords as arguments. After rotating a password, existing sessions should also be revoked. Re-grant each affected role or clear the sessions table as the database owner.

Integration Engineers edit, test and request approval. Approvers approve or reject. Operators stage, activate, suspend, roll back, test connectivity and run jobs. Viewers and Auditors have read access only. Administrators can perform all actions. Role restrictions are enforced at the API. Some controls remain visible for restricted users and report a permission error if used.

This local roles demonstration has no self-registration or external identity provider. Use one browser profile per identity for concurrent sessions. Never give untrusted users access to the database or server environment.

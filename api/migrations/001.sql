BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS users(
  id TEXT PRIMARY KEY, name TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions(
  digest TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
  expires REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_expiry ON sessions(expires);
CREATE TABLE IF NOT EXISTS workspaces(
  id TEXT PRIMARY KEY, name TEXT NOT NULL, profile TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS memberships(
  workspace TEXT NOT NULL REFERENCES workspaces(id), user_id TEXT NOT NULL REFERENCES users(id),
  role TEXT NOT NULL CHECK (role IN ('Administrator','Integration Engineer','Operator','Approver','Auditor','Viewer')),
  PRIMARY KEY(workspace,user_id)
);
CREATE INDEX IF NOT EXISTS user_memberships ON memberships(user_id,workspace);
CREATE TABLE IF NOT EXISTS audit(
  id INTEGER PRIMARY KEY, workspace TEXT NOT NULL REFERENCES workspaces(id),
  timestamp TEXT NOT NULL, actor TEXT NOT NULL REFERENCES users(id),
  action TEXT NOT NULL, detail TEXT NOT NULL, version INTEGER, correlation TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS workspace_events ON audit(workspace,id DESC);
PRAGMA user_version=1;
COMMIT;

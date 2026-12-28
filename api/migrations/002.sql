BEGIN IMMEDIATE;
CREATE TABLE connectors(
  id TEXT PRIMARY KEY, workspace TEXT NOT NULL REFERENCES workspaces(id), name TEXT NOT NULL,
  kind TEXT NOT NULL, status TEXT NOT NULL, simulated INTEGER NOT NULL, writable INTEGER NOT NULL,
  source_ref TEXT, records TEXT NOT NULL, UNIQUE(workspace,id), UNIQUE(workspace,name),
  CHECK(writable=0 OR simulated=1)
);
CREATE TABLE snapshots(
  workspace TEXT NOT NULL, connector TEXT NOT NULL, version INTEGER NOT NULL, fields TEXT NOT NULL,
  created TEXT NOT NULL, PRIMARY KEY(workspace,connector,version),
  FOREIGN KEY(workspace,connector) REFERENCES connectors(workspace,id)
);
CREATE TABLE mappings(
  workspace TEXT NOT NULL, version INTEGER NOT NULL, source TEXT NOT NULL, target TEXT NOT NULL,
  source_version INTEGER NOT NULL, target_version INTEGER NOT NULL, rules TEXT NOT NULL,
  reviewed INTEGER NOT NULL, created TEXT NOT NULL,
  PRIMARY KEY(workspace,version),
  FOREIGN KEY(workspace,source,source_version) REFERENCES snapshots(workspace,connector,version),
  FOREIGN KEY(workspace,target,target_version) REFERENCES snapshots(workspace,connector,version)
);
CREATE TABLE webhooks(
  workspace TEXT NOT NULL, connector TEXT NOT NULL, event TEXT NOT NULL, created TEXT NOT NULL,
  PRIMARY KEY(workspace,connector,event),
  FOREIGN KEY(workspace,connector) REFERENCES connectors(workspace,id)
);
CREATE TABLE drift(
  id INTEGER PRIMARY KEY, workspace TEXT NOT NULL, connector TEXT NOT NULL, version INTEGER NOT NULL,
  changes TEXT NOT NULL, proposal TEXT, applied INTEGER, created TEXT NOT NULL,
  FOREIGN KEY(workspace,connector,version) REFERENCES snapshots(workspace,connector,version)
);
CREATE INDEX tenant_drift ON drift(workspace,id DESC);
PRAGMA user_version=2;
COMMIT;

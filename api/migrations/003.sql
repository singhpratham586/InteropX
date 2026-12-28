BEGIN IMMEDIATE;
CREATE TABLE adapters(
  id TEXT PRIMARY KEY, workspace TEXT NOT NULL, version INTEGER NOT NULL, mapping INTEGER NOT NULL,
  spec TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN
    ('draft','validated','pending','approved','staged','active','rejected','suspended','superseded')),
  created TEXT NOT NULL, UNIQUE(workspace,id), UNIQUE(workspace,version),
  FOREIGN KEY(workspace,mapping) REFERENCES mappings(workspace,version)
);
CREATE TRIGGER lock_spec BEFORE UPDATE OF id,workspace,version,mapping,spec,created ON adapters
  BEGIN SELECT RAISE(ABORT,'Immutable adapter'); END;
CREATE UNIQUE INDEX one_active ON adapters(workspace) WHERE status='active';
CREATE TABLE tests(
  id INTEGER PRIMARY KEY, workspace TEXT NOT NULL, adapter TEXT NOT NULL, suite TEXT NOT NULL,
  passed INTEGER NOT NULL, result TEXT NOT NULL, created TEXT NOT NULL,
  FOREIGN KEY(workspace,adapter) REFERENCES adapters(workspace,id)
);
CREATE INDEX test_history ON tests(workspace,adapter,id DESC);
CREATE TABLE approvals(
  id INTEGER PRIMARY KEY, workspace TEXT NOT NULL, adapter TEXT NOT NULL, test INTEGER REFERENCES tests(id),
  actor TEXT NOT NULL REFERENCES users(id), decision TEXT NOT NULL, created TEXT NOT NULL,
  FOREIGN KEY(workspace,adapter) REFERENCES adapters(workspace,id)
);
CREATE TABLE releases(
  id INTEGER PRIMARY KEY, workspace TEXT NOT NULL, adapter TEXT NOT NULL, action TEXT NOT NULL,
  actor TEXT NOT NULL REFERENCES users(id), created TEXT NOT NULL,
  FOREIGN KEY(workspace,adapter) REFERENCES adapters(workspace,id)
);
CREATE TABLE benchmarks(
  id INTEGER PRIMARY KEY, workspace TEXT NOT NULL REFERENCES workspaces(id),
  data TEXT NOT NULL, created TEXT NOT NULL
);
PRAGMA user_version=3;
COMMIT;

BEGIN IMMEDIATE;
CREATE TABLE jobs(
  id TEXT PRIMARY KEY, workspace TEXT NOT NULL, adapter TEXT NOT NULL,
  actor TEXT NOT NULL REFERENCES users(id), created TEXT NOT NULL, status TEXT NOT NULL,
  FOREIGN KEY(workspace,adapter) REFERENCES adapters(workspace,id), UNIQUE(workspace,id)
);
CREATE TABLE executions(
  id TEXT PRIMARY KEY, workspace TEXT NOT NULL, version INTEGER NOT NULL, time TEXT NOT NULL,
  status TEXT NOT NULL, success INTEGER NOT NULL, failed INTEGER NOT NULL, duplicates INTEGER NOT NULL,
  latency REAL NOT NULL, detail TEXT NOT NULL, retries INTEGER NOT NULL, queueMs REAL NOT NULL,
  FOREIGN KEY(workspace,id) REFERENCES jobs(workspace,id)
);
CREATE INDEX latest_execution ON executions(workspace,time DESC);
CREATE TABLE delivered(
  workspace TEXT NOT NULL, target TEXT NOT NULL, identity TEXT NOT NULL, record TEXT NOT NULL,
  job TEXT NOT NULL, created TEXT NOT NULL, PRIMARY KEY(workspace,target,identity),
  FOREIGN KEY(workspace,target) REFERENCES connectors(workspace,id),
  FOREIGN KEY(workspace,job) REFERENCES jobs(workspace,id)
);
CREATE TABLE dead_letters(
  workspace TEXT NOT NULL, job TEXT NOT NULL, ordinal INTEGER NOT NULL, reason TEXT NOT NULL,
  PRIMARY KEY(workspace,job,ordinal), FOREIGN KEY(workspace,job) REFERENCES jobs(workspace,id)
);
PRAGMA user_version=4;
COMMIT;

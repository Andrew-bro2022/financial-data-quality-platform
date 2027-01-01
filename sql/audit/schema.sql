-- SQLite metadata for a single business date. Only committed attempts are visible.
CREATE TABLE IF NOT EXISTS attempts (
    sequence INTEGER PRIMARY KEY,
    attempt_id TEXT UNIQUE NOT NULL,
    run_id TEXT NOT NULL,
    identity TEXT,
    status TEXT NOT NULL CHECK (status IN ('PASS','FAIL','ERROR')),
    started_at TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    source TEXT NOT NULL,
    target TEXT NOT NULL,
    rule_version TEXT NOT NULL,
    processing_version TEXT NOT NULL,
    error TEXT,
    manifest TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS canonical_result ON attempts(identity)
WHERE attempt_id = run_id AND status IN ('PASS', 'FAIL');

CREATE VIEW IF NOT EXISTS last_pass AS
SELECT run_id FROM attempts
WHERE status = 'PASS' AND attempt_id = run_id
ORDER BY sequence DESC LIMIT 1;

CREATE TABLE IF NOT EXISTS issues (
    issue_key TEXT NOT NULL,
    first_run_id TEXT NOT NULL,
    resolved_run_id TEXT,
    PRIMARY KEY (issue_key, first_run_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_episode ON issues(issue_key)
WHERE resolved_run_id IS NULL;

CREATE TABLE IF NOT EXISTS nutrilens_meals (
    id TEXT PRIMARY KEY,
    owner_hash TEXT NOT NULL,
    created TEXT NOT NULL,
    sample BOOLEAN NOT NULL,
    items TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS nutrilens_recent
    ON nutrilens_meals (owner_hash, created DESC);

-- Additive migration. The original tables and primary keys remain unchanged.
CREATE TABLE IF NOT EXISTS request_receipts (
    key TEXT PRIMARY KEY,
    fingerprint TEXT NOT NULL,
    response TEXT NOT NULL,
    created INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS profile_credentials (
    user_id TEXT PRIMARY KEY REFERENCES users(id),
    salt BLOB NOT NULL,
    verifier BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS schedule_owner (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    user_id TEXT UNIQUE NOT NULL REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS care_links (
    patient_id TEXT REFERENCES users(id),
    caregiver_id TEXT REFERENCES users(id),
    PRIMARY KEY(patient_id, caregiver_id)
);
CREATE TABLE IF NOT EXISTS snapshot_versions (
    user_id TEXT PRIMARY KEY REFERENCES users(id),
    revision INTEGER NOT NULL
);
INSERT OR IGNORE INTO snapshot_versions(user_id,revision)
SELECT mobile_snapshots.user_id, 1 FROM mobile_snapshots JOIN users ON users.id = mobile_snapshots.user_id;
CREATE TABLE IF NOT EXISTS mobile_schedule (
    medication_id TEXT PRIMARY KEY REFERENCES medications(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id),
    window_id TEXT NOT NULL
);

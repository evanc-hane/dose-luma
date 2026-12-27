-- Use offline on a backup copy. Removes credentials, ownership, revisions and replay history.
BEGIN IMMEDIATE;
DROP TABLE IF EXISTS mobile_schedule;
DROP TABLE IF EXISTS snapshot_versions;
DROP TABLE IF EXISTS care_links;
DROP TABLE IF EXISTS schedule_owner;
DROP TABLE IF EXISTS profile_credentials;
DROP TABLE IF EXISTS request_receipts;
COMMIT;

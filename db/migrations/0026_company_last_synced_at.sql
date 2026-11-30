-- 0026_company_last_synced_at.sql
-- Track the last successful SEC synchronization for each company.

BEGIN;

ALTER TABLE companies
    ADD COLUMN IF NOT EXISTS last_synced_at TIMESTAMPTZ;

COMMENT ON COLUMN companies.last_synced_at IS
    'Timestamp of the last successful SEC synchronization for this company.';

COMMIT;

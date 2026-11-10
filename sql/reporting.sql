CREATE TABLE IF NOT EXISTS reporting_incidents (
    incident_id UUID PRIMARY KEY,
    office_country CHAR(2) NOT NULL CHECK (office_country IN ('FI','SE','DE')),
    category TEXT NOT NULL,
    priority TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL,
    record_version INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sync_state (
    office_country CHAR(2) PRIMARY KEY,
    last_attempt TIMESTAMPTZ,
    last_success TIMESTAMPTZ,
    consecutive_failures INTEGER NOT NULL DEFAULT 0,
    error TEXT
);

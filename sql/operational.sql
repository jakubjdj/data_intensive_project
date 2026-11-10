CREATE TABLE IF NOT EXISTS offices (
    office_id UUID PRIMARY KEY,
    office_country CHAR(2) NOT NULL CHECK (office_country IN ('FI','SE','DE')),
    office_name TEXT NOT NULL,
    address TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS users (
    user_id UUID PRIMARY KEY,
    office_id UUID NOT NULL REFERENCES offices,
    home_country CHAR(2) NOT NULL CHECK (home_country IN ('FI','SE','DE')),
    current_country CHAR(2) NOT NULL CHECK (current_country IN ('FI','SE','DE')),
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    email TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('Employee','Local IT','Global IT','Administrator')),
    active BOOLEAN NOT NULL DEFAULT TRUE,
    record_version INTEGER NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX IF NOT EXISTS users_email ON users(home_country,lower(email));
CREATE TABLE IF NOT EXISTS incidents (
    incident_id UUID PRIMARY KEY,
    office_id UUID NOT NULL REFERENCES offices,
    reporter_id UUID NOT NULL REFERENCES users,
    assignee_id UUID REFERENCES users,
    title TEXT NOT NULL CHECK (length(trim(title)) BETWEEN 1 AND 160),
    description TEXT NOT NULL CHECK (length(trim(description)) BETWEEN 1 AND 10000),
    category TEXT NOT NULL CHECK (category IN ('Hardware','Software','Network','Access','Email','Other')),
    priority TEXT NOT NULL CHECK (priority IN ('Low','Normal','High','Critical')),
    status TEXT NOT NULL DEFAULT 'Open' CHECK (status IN ('Open','In Progress','Resolved','Closed')),
    resolution TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    record_version INTEGER NOT NULL DEFAULT 0 CHECK (record_version >= 0),
    CHECK (status NOT IN ('Resolved','Closed') OR length(trim(resolution)) > 0)
);
CREATE INDEX IF NOT EXISTS incidents_reporter ON incidents(reporter_id);
CREATE INDEX IF NOT EXISTS incidents_queue ON incidents(status, priority);
CREATE TABLE IF NOT EXISTS history (
    history_id UUID PRIMARY KEY,
    incident_id UUID NOT NULL REFERENCES incidents ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users,
    action TEXT NOT NULL,
    old_status TEXT,
    new_status TEXT,
    comment TEXT NOT NULL DEFAULT '',
    changes JSONB NOT NULL DEFAULT '{}',
    changed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS history_incident ON history(incident_id,changed_at);
CREATE TABLE IF NOT EXISTS admin_audit (
    audit_id UUID PRIMARY KEY,
    actor_id UUID NOT NULL,
    action TEXT NOT NULL,
    entity_id UUID NOT NULL,
    changes JSONB NOT NULL,
    changed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

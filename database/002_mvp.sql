-- Applied atomically by the ticket service after schema.sql.
ALTER TABLE tickets
    ADD COLUMN profile text NOT NULL,
    ADD COLUMN desk text NOT NULL,
    ADD COLUMN title text NOT NULL,
    ADD COLUMN route text NOT NULL DEFAULT 'admin'
        CHECK (route IN ('answer','clarify','admin')),
    ADD COLUMN suggestion boolean NOT NULL DEFAULT false;
CREATE INDEX desk_tickets ON tickets (desk, profile, id);
ALTER TABLE status_events ADD COLUMN note text;
ALTER TABLE messages ADD COLUMN revision integer NOT NULL CHECK (revision > 0);
ALTER TABLE decisions
    ADD COLUMN prompt_version text,
    ADD COLUMN input_tokens integer,
    ADD COLUMN output_tokens integer;
CREATE TABLE analysis_jobs (
    request_id uuid PRIMARY KEY,
    ticket_id bigint NOT NULL REFERENCES tickets,
    revision integer NOT NULL,
    started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    completed_at timestamptz,
    UNIQUE (ticket_id, revision)
);
CREATE INDEX pending_jobs ON analysis_jobs(started_at) WHERE completed_at IS NULL;

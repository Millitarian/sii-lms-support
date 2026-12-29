-- Initial PostgreSQL schema. Only the ticket service owns this database.
BEGIN;
CREATE TABLE tickets (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    owner_ref text NOT NULL,
    client_key uuid NOT NULL,
    status text NOT NULL DEFAULT 'open' CHECK (status IN ('open','closed')),
    revision integer NOT NULL DEFAULT 1 CHECK (revision > 0),
    priority text NOT NULL DEFAULT 'unknown' CHECK (priority IN ('normal','high','unknown')),
    category text NOT NULL DEFAULT 'other',
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE(owner_ref,client_key)
);
CREATE INDEX inbox ON tickets (status,created_at DESC);
CREATE TABLE status_events (
    ticket_id bigint REFERENCES tickets,
    revision integer CHECK (revision > 0),
    status text NOT NULL CHECK (status IN ('open','closed')),
    actor_ref text NOT NULL,
    at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (ticket_id,revision)
);
CREATE TABLE assignments (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ticket_id bigint NOT NULL REFERENCES tickets,
    admin_ref text NOT NULL,
    assigned_at timestamptz NOT NULL DEFAULT now(),
    released_at timestamptz CHECK (released_at >= assigned_at)
);
CREATE UNIQUE INDEX one_active_assignment ON assignments(ticket_id) WHERE released_at IS NULL;
CREATE TABLE articles (
    article_id text,
    version integer CHECK (version > 0),
    scope text NOT NULL,
    body text NOT NULL CHECK (length(trim(body))>0),
    published boolean NOT NULL DEFAULT false,
    PRIMARY KEY(article_id,version)
);
CREATE TABLE decisions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ticket_id bigint NOT NULL REFERENCES tickets,
    revision integer NOT NULL CHECK (revision>0),
    request_id uuid NOT NULL UNIQUE,
    suggested_route text NOT NULL CHECK (suggested_route IN ('answer','clarify','admin','unavailable')),
    applied_route text NOT NULL CHECK (applied_route IN ('answer','clarify','admin','discarded')),
    priority text NOT NULL CHECK (priority IN ('normal','high','unknown')),
    reason text NOT NULL,
    model_version text NOT NULL,
    elapsed_ms integer NOT NULL CHECK (elapsed_ms>=0),
    UNIQUE(ticket_id,id)
);
CREATE TABLE decision_sources (
    decision_id bigint REFERENCES decisions,
    article_id text,
    version integer,
    PRIMARY KEY(decision_id,article_id,version),
    FOREIGN KEY(article_id,version) REFERENCES articles(article_id,version)
);
CREATE TABLE messages (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ticket_id bigint NOT NULL REFERENCES tickets,
    author text NOT NULL CHECK (author IN ('user','assistant','admin')),
    body text NOT NULL CHECK (length(trim(body)) BETWEEN 1 AND 2000),
    decision_id bigint,
    at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY(ticket_id,decision_id) REFERENCES decisions(ticket_id,id)
);
CREATE INDEX thread_history ON messages(ticket_id,id);
COMMIT;

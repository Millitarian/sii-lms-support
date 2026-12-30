-- Quota is per synthetic desk/profile. A retry of the same job has one hold.
CREATE TABLE daily_usage (
  owner_ref text NOT NULL,
  day date NOT NULL,
  requests integer NOT NULL DEFAULT 0,
  tokens bigint NOT NULL DEFAULT 0,
  reserved bigint NOT NULL DEFAULT 0 CHECK(reserved >= 0),
  PRIMARY KEY(owner_ref, day)
);
CREATE TABLE request_budget (
  request_id uuid PRIMARY KEY REFERENCES analysis_jobs(request_id),
  owner_ref text NOT NULL,
  day date NOT NULL,
  mode text NOT NULL,
  hold integer NOT NULL,
  alert text,
  finished boolean NOT NULL DEFAULT false,
  FOREIGN KEY(owner_ref,day) REFERENCES daily_usage(owner_ref,day)
);
CREATE TABLE scope_revocations (
  desk text NOT NULL,
  profile text NOT NULL,
  entitlement text NOT NULL,
  PRIMARY KEY (desk, profile, entitlement)
);
ALTER TABLE tickets ADD COLUMN target text;
CREATE TABLE triage_log (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  at timestamptz NOT NULL DEFAULT clock_timestamp(),
  request_id uuid NOT NULL,
  component text NOT NULL,
  state text NOT NULL,
  duration_ms int NOT NULL,
  tokens int NOT NULL
);
CREATE INDEX triage_request ON triage_log(request_id);
CREATE VIEW support_decisions AS
 SELECT j.started_at AS at, d.request_id::text AS request_id, d.applied_route AS route,
        d.model_version AS provider, d.priority, d.elapsed_ms,
        coalesce(d.input_tokens,0)+coalesce(d.output_tokens,0) AS tokens,
        b.alert, d.prompt_version
 FROM decisions d JOIN analysis_jobs j USING (request_id)
 LEFT JOIN request_budget b USING(request_id);

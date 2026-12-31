CREATE EXTENSION IF NOT EXISTS vector;
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='pramaan_app') THEN CREATE ROLE pramaan_app LOGIN PASSWORD 'app_demo'; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='pramaan_worker') THEN CREATE ROLE pramaan_worker LOGIN PASSWORD 'worker_demo'; END IF;
EXCEPTION WHEN insufficient_privilege THEN RAISE NOTICE 'This host gives one database user. Campus isolation still applies to it.';
END $$;

CREATE TABLE campuses (id text PRIMARY KEY, name text NOT NULL, short_name text NOT NULL, notice text NOT NULL DEFAULT '');
CREATE TABLE departments (
  campus_id text NOT NULL REFERENCES campuses, id text NOT NULL, name text NOT NULL,
  topics text[] NOT NULL DEFAULT '{}', contact text NOT NULL DEFAULT '', PRIMARY KEY (campus_id, id));
CREATE TABLE topic_versions (campus_id text NOT NULL REFERENCES campuses, topic text NOT NULL, version bigint NOT NULL DEFAULT 1, PRIMARY KEY (campus_id, topic));
CREATE TABLE documents (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, campus_id text NOT NULL REFERENCES campuses,
  title text NOT NULL, period text NOT NULL DEFAULT '', topics text[] NOT NULL, department_id text NOT NULL,
  status text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','approved','superseded','archived')),
  effective_from timestamptz, effective_to timestamptz, source_url text NOT NULL DEFAULT '', file_path text NOT NULL, sha256 text NOT NULL,
  supersedes_id bigint REFERENCES documents, last_checked timestamptz NOT NULL DEFAULT now(),
  created_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), approved_by text, approved_at timestamptz,
  FOREIGN KEY (campus_id, department_id) REFERENCES departments (campus_id, id));
CREATE INDEX ON documents (campus_id, status);
CREATE TABLE passages (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, campus_id text NOT NULL, document_id bigint NOT NULL REFERENCES documents ON DELETE CASCADE,
  ordinal int NOT NULL, page int, heading text NOT NULL DEFAULT '', lines text[] NOT NULL,
  outdated_lines int[] NOT NULL DEFAULT '{}', link_only boolean NOT NULL DEFAULT false,
  programme text, batch_from int, batch_to int,
  tsv tsvector NOT NULL, embedding vector(384));
CREATE INDEX ON passages USING gin (tsv);
CREATE INDEX ON passages (campus_id, document_id);
CREATE TABLE asks (
  id uuid PRIMARY KEY, campus_id text NOT NULL, student text NOT NULL, question text NOT NULL, outcome text NOT NULL, reason text NOT NULL DEFAULT '',
  source text NOT NULL, model text, topics text[] NOT NULL DEFAULT '{}', payload jsonb NOT NULL, ms int NOT NULL, at timestamptz NOT NULL DEFAULT now());
CREATE INDEX ON asks (campus_id, at DESC);
CREATE TABLE question_stats (campus_id text NOT NULL, norm text NOT NULL, question text NOT NULL, topics text[] NOT NULL DEFAULT '{}', hits bigint NOT NULL DEFAULT 1, PRIMARY KEY (campus_id, norm));
CREATE SEQUENCE ticket_number START 1001;
CREATE TABLE tickets (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, number text NOT NULL UNIQUE DEFAULT 'P-' || nextval('ticket_number'),
  campus_id text NOT NULL, kind text NOT NULL DEFAULT 'question' CHECK (kind IN ('question','document_issue')), student text, question text NOT NULL, note text NOT NULL DEFAULT '',
  reason text NOT NULL, evidence jsonb NOT NULL DEFAULT '[]', department_id text NOT NULL, routed_by text NOT NULL,
  status text NOT NULL DEFAULT 'saved' CHECK (status IN ('saved','delivered','in_progress','resolved','needs_attention')),
  reply text NOT NULL DEFAULT '', idem_key text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (campus_id, idem_key), FOREIGN KEY (campus_id, department_id) REFERENCES departments (campus_id, id));
CREATE INDEX ON tickets (campus_id, status, created_at DESC);
CREATE TABLE jobs (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, campus_id text NOT NULL, kind text NOT NULL, payload jsonb NOT NULL,
  status text NOT NULL DEFAULT 'ready' CHECK (status IN ('ready','running','done','dead')),
  attempts int NOT NULL DEFAULT 0, run_at timestamptz NOT NULL DEFAULT now(), locked_at timestamptz, last_error text NOT NULL DEFAULT '');
CREATE INDEX ON jobs (run_at) WHERE status IN ('ready','running');
CREATE TABLE audit_log (id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, campus_id text NOT NULL, actor text NOT NULL, action text NOT NULL, detail jsonb NOT NULL DEFAULT '{}', at timestamptz NOT NULL DEFAULT now());
CREATE INDEX ON audit_log (campus_id, id DESC);
CREATE TABLE ai_calls (id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, model text NOT NULL, ok boolean NOT NULL, tokens_in int NOT NULL, tokens_out int NOT NULL, cost_usd numeric(12,8) NOT NULL, ms int NOT NULL, error text NOT NULL DEFAULT '', at timestamptz NOT NULL DEFAULT now());
CREATE TABLE answer_cache (key text PRIMARY KEY, campus_id text NOT NULL, payload jsonb NOT NULL, valid_until timestamptz NOT NULL);

DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='pramaan_worker') THEN
GRANT USAGE ON SCHEMA public TO pramaan_app, pramaan_worker;
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA public TO pramaan_app, pramaan_worker;
GRANT DELETE ON passages, answer_cache TO pramaan_app, pramaan_worker;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO pramaan_app, pramaan_worker;
-- The audit log can be added to and read, never changed.
REVOKE UPDATE, DELETE ON audit_log FROM pramaan_app, pramaan_worker;
END IF; END $$;
CREATE FUNCTION keep_audit() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'The audit log cannot be changed'; END $$;
CREATE TRIGGER keep_audit BEFORE UPDATE OR DELETE ON audit_log FOR EACH ROW EXECUTE FUNCTION keep_audit();
-- Campus isolation enforced by the database itself. With no campus set, no rows are visible.
DO $$ DECLARE t text; BEGIN
  FOREACH t IN ARRAY ARRAY['departments','topic_versions','documents','passages','asks','question_stats','tickets','jobs','audit_log','answer_cache'] LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);  -- also for the user that owns the tables
    EXECUTE format('CREATE POLICY campus ON %I USING (campus_id = current_setting(''app.campus'', true)) WITH CHECK (campus_id = current_setting(''app.campus'', true))', t);
  END LOOP;
END $$;

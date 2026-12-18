ALTER TABLE access_keys ADD COLUMN IF NOT EXISTS name text NOT NULL DEFAULT 'Default';
ALTER TABLE access_keys ADD COLUMN IF NOT EXISTS paused boolean NOT NULL DEFAULT false;
ALTER TABLE access_keys ADD COLUMN IF NOT EXISTS version int NOT NULL DEFAULT 1;
CREATE TABLE IF NOT EXISTS audit_events(
  id bigserial PRIMARY KEY, at timestamptz DEFAULT now(), action text NOT NULL,
  target int NOT NULL, details jsonb NOT NULL);
CREATE TABLE IF NOT EXISTS requests(
  id bigserial PRIMARY KEY, at timestamptz DEFAULT now(), key_id int REFERENCES access_keys,
  model text NOT NULL, status text NOT NULL, tokens bigint NOT NULL,cost bigint NOT NULL);

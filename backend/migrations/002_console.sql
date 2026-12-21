ALTER TABLE access_keys ADD COLUMN IF NOT EXISTS name text NOT NULL DEFAULT '';
CREATE TABLE IF NOT EXISTS audit_events(
 id bigserial PRIMARY KEY, created_at timestamptz DEFAULT now(), action text NOT NULL,target text NOT NULL
);
CREATE TABLE IF NOT EXISTS requests(
 id bigserial PRIMARY KEY, created_at timestamptz DEFAULT now(), key_id integer REFERENCES access_keys,
 model text NOT NULL, tokens bigint NOT NULL, cost bigint NOT NULL, status text NOT NULL DEFAULT 'Reserved'
);
CREATE TABLE IF NOT EXISTS preferences(
 id boolean PRIMARY KEY CHECK(id), bedrock boolean NOT NULL DEFAULT false,
 cents integer NOT NULL DEFAULT 1000, quota bigint NOT NULL DEFAULT 1000000,
 threshold int NOT NULL DEFAULT 80
);
INSERT INTO preferences(id) VALUES(true) ON CONFLICT DO NOTHING;

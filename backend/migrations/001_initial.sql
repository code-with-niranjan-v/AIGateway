CREATE TABLE IF NOT EXISTS teams(id serial PRIMARY KEY, name text UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS members(id serial PRIMARY KEY, name text NOT NULL,
    team int REFERENCES teams NOT NULL, UNIQUE(team,name));
CREATE TABLE IF NOT EXISTS access_keys(
    id serial PRIMARY KEY, member int REFERENCES members NOT NULL,
    digest text UNIQUE NOT NULL, prefix text NOT NULL, model text NOT NULL,
    budget bigint NOT NULL, quota bigint NOT NULL, spent bigint DEFAULT 0,
    used bigint DEFAULT 0, active boolean DEFAULT true);
ALTER TABLE access_keys ADD COLUMN IF NOT EXISTS allow_tools boolean NOT NULL DEFAULT true;
ALTER TABLE access_keys ADD COLUMN IF NOT EXISTS max_tool_rounds integer
    CHECK (max_tool_rounds > 0);
ALTER TABLE access_keys ADD COLUMN IF NOT EXISTS settings jsonb NOT NULL DEFAULT '{}';
ALTER TABLE access_keys ADD COLUMN IF NOT EXISTS version int NOT NULL DEFAULT 1;

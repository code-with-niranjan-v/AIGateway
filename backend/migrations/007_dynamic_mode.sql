-- Keep existing keys strict. New keys receive explicit defaults from KeyCreate.
ALTER TABLE access_keys ADD COLUMN IF NOT EXISTS dynamic_mode boolean NOT NULL DEFAULT false;
ALTER TABLE access_keys ADD COLUMN IF NOT EXISTS min_output_tokens integer NOT NULL DEFAULT 1 CHECK (min_output_tokens > 0);

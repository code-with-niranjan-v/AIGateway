ALTER TABLE console_requests ADD COLUMN IF NOT EXISTS upstream_status smallint;
ALTER TABLE console_requests ADD COLUMN IF NOT EXISTS error_message varchar(600);

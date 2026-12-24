CREATE TABLE IF NOT EXISTS console_chat_logs (
    id bigserial PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now(),
    key_id integer NOT NULL REFERENCES access_keys,
    request_id bigint REFERENCES console_requests ON DELETE SET NULL,
    model text NOT NULL,
    provider text,
    streamed boolean NOT NULL,
    error text,
    client_messages text NOT NULL,
    provider_response text
);
CREATE INDEX IF NOT EXISTS chat_logs_created ON console_chat_logs(created_at);

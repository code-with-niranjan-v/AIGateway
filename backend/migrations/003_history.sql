-- Enterprise databases use "at" and require numeric audit targets and details.
-- Preserve the original tables for branch switching. Import history once,
-- keeping the same IDs so existing links and usage records remain valid.
DO $$
BEGIN
    IF to_regclass('console_requests') IS NULL THEN
        CREATE TABLE console_requests (
            id bigserial PRIMARY KEY, created_at timestamptz DEFAULT now(),
            key_id integer REFERENCES access_keys, model text NOT NULL,
            tokens bigint NOT NULL, cost bigint NOT NULL,
            status text NOT NULL DEFAULT 'Reserved'
        );
        INSERT INTO console_requests(id,created_at,key_id,model,tokens,cost,status)
        SELECT id,coalesce(to_jsonb(r)->>'created_at',to_jsonb(r)->>'at')::timestamptz,
               key_id,model,tokens,cost,status FROM requests r;
        PERFORM setval(pg_get_serial_sequence('console_requests','id'),
                       coalesce(max(id),0)+1,false) FROM console_requests;
    END IF;
    IF to_regclass('console_audit_events') IS NULL THEN
        CREATE TABLE console_audit_events (
            id bigserial PRIMARY KEY, created_at timestamptz DEFAULT now(),
            action text NOT NULL, target text NOT NULL
        );
        INSERT INTO console_audit_events(id,created_at,action,target)
        SELECT id,coalesce(to_jsonb(a)->>'created_at',to_jsonb(a)->>'at')::timestamptz,
               action,target::text FROM audit_events a;
        PERFORM setval(pg_get_serial_sequence('console_audit_events','id'),
                       coalesce(max(id),0)+1,false) FROM console_audit_events;
    END IF;
END $$;

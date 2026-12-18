from psycopg.types.json import Jsonb


def record(c, action, target, **details):
    c.execute(
        "INSERT INTO audit_events(action,target,details) VALUES (%s,%s,%s)",
        (action, target, Jsonb(details)),
    )

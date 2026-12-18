import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

dsn = os.getenv("DATABASE_URL")
if not dsn:
    import pgserver

    postgres = pgserver.get_server(".local/db")
    dsn = postgres.get_uri()


def db():
    return psycopg.connect(dsn, row_factory=dict_row)


def migrate(conn):
    # Run each migration once, including when several app processes start together.
    conn.execute("SELECT pg_advisory_xact_lock(824516172)")
    conn.execute("""CREATE TABLE IF NOT EXISTS gateway_migrations (
        filename text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())""")
    for script in sorted(Path(__file__).with_name("migrations").glob("*.sql")):
        if not conn.execute(
            "SELECT 1 FROM gateway_migrations WHERE filename=%s", (script.name,)
        ).fetchone():
            conn.execute(script.read_text(encoding="utf-8"))
            conn.execute(
                "INSERT INTO gateway_migrations(filename) VALUES (%s)", (script.name,)
            )


with db() as connection:
    migrate(connection)

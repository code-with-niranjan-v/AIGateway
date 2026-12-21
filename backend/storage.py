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


with db() as conn:
    for migration in sorted(Path(__file__).with_name("migrations").glob("*.sql")):
        conn.execute(migration.read_text())

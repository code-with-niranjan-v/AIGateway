"""Prepare the gateway database on an existing PostgreSQL server."""

import os
from getpass import getpass

import psycopg
from dotenv import dotenv_values
from psycopg import sql
from psycopg.conninfo import make_conninfo


def prepare_database():
    config = dotenv_values(
        ".local/postgres.env", interpolate=False, encoding="utf-8-sig"
    )

    def setting(name, default=""):
        return os.getenv(name, config.get(name) or default)

    user = setting("POSTGRES_USER", "postgres")
    database = setting("POSTGRES_DB", "aigateway")
    options = dict(
        host=setting("POSTGRES_HOST", "localhost"),
        port=setting("POSTGRES_PORT", "5432"),
        user=user,
        connect_timeout=5,
    )
    options["password"] = setting("POSTGRES_PASSWORD") or getpass(
        f"PostgreSQL password for {user}: "
    )
    with psycopg.connect(dbname="postgres", autocommit=True, **options) as conn:
        if not conn.execute(
            "SELECT 1 FROM pg_database WHERE datname=%s", (database,)
        ).fetchone():
            try:
                conn.execute(
                    sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database))
                )
            except psycopg.errors.DuplicateDatabase:
                pass
    return make_conninfo(dbname=database, **options)

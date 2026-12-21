import psycopg
from fastapi import HTTPException

from backend.models.member import Member
from backend.models.team import Team
from backend.services.audit import audit
from backend.services.pricing import check_provider
from backend.storage import db


def insert(sql, params, action, model=None):
    try:
        with db() as c:
            if model:
                check_provider(c, model)
            row = c.execute(sql + " RETURNING id", params).fetchone()
            audit(c, action, row["id"])
            return row
    except psycopg.IntegrityError:
        raise HTTPException(409, "Duplicate name or missing team or member")


def team(data: Team):
    return insert("INSERT INTO teams(name) VALUES (%s)", (data.name,), "Created team")


def member(data: Member):
    return insert(
        "INSERT INTO members(name,team) VALUES (%s,%s)",
        (data.name, data.team),
        "Created user",
    )

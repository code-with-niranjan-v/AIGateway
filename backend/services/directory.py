import psycopg
from fastapi import HTTPException

from backend.models.member import Member
from backend.models.team import Team
from backend.storage import db

from .audit import record


def create(data: Team | Member):
    try:
        with db() as c:
            if isinstance(data, Member):
                row = c.execute(
                    "INSERT INTO members(name,team) VALUES (%s,%s) RETURNING id",
                    (data.name, data.team),
                ).fetchone()
                action = "User created"
            else:
                row = c.execute(
                    "INSERT INTO teams(name) VALUES (%s) RETURNING id", (data.name,)
                ).fetchone()
                action = "Team created"
            record(c, action, row["id"], **data.model_dump())
            return row
    except psycopg.IntegrityError:
        raise HTTPException(409, "Duplicate name or missing team")

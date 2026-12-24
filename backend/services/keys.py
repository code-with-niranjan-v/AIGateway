import hashlib
import secrets

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from psycopg.types.json import Jsonb

from backend.models.key_create import KeyCreate
from backend.models.key_edit import KeyEdit
from backend.services.audit import audit
from backend.services.pricing import check_provider
from backend.storage import db

from .directory import insert


def issue(data: KeyCreate):
    key = "sk-aig-" + secrets.token_urlsafe(32)
    row = insert(
        """INSERT INTO access_keys(name,member,digest,prefix,model,budget,quota,allow_tools,max_tool_rounds,settings,dynamic_mode,min_output_tokens)
              VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (
            data.name or "",
            data.member,
            hashlib.sha256(key.encode()).hexdigest(),
            key[:14],
            data.model,
            data.cents * 10**7,
            data.quota,
            data.allow_tools,
            data.max_tool_rounds,
            Jsonb(data.settings.model_dump()),
            data.dynamic_mode,
            data.min_output_tokens,
        ),
        "Created key",
        data.model,
    )
    return JSONResponse(
        {"key": key, "id": row["id"]}, headers={"Cache-Control": "no-store"}
    )


def edit_key(key_id: int, data: KeyEdit):
    budget = data.cents * 10**7
    with db() as c:
        check_provider(c, data.model)
        row = c.execute(
            """SELECT used,spent,active,version,max_tool_rounds FROM access_keys
                           WHERE id=%s FOR UPDATE""",
            (key_id,),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Key not found")
        if not row["active"] or row["version"] != data.version:
            raise HTTPException(
                409, "Key changed or revoked. Close and refresh before retrying."
            )
        if row["used"] > data.quota or row["spent"] > budget:
            raise HTTPException(409, "Limits must cover usage and pending requests")
        limit = (
            data.max_tool_rounds
            if "max_tool_rounds" in data.model_fields_set
            else row["max_tool_rounds"]
        )
        c.execute(
            """UPDATE access_keys SET name=COALESCE(%s,name),model=%s,budget=%s,quota=%s,
                     dynamic_mode=COALESCE(%s,dynamic_mode),min_output_tokens=COALESCE(%s,min_output_tokens),
                     allow_tools=%s,max_tool_rounds=%s,settings=COALESCE(%s,settings),version=version+1 WHERE id=%s""",
            (
                data.name,
                data.model,
                budget,
                data.quota,
                data.dynamic_mode if "dynamic_mode" in data.model_fields_set else None,
                data.min_output_tokens
                if "min_output_tokens" in data.model_fields_set
                else None,
                data.allow_tools,
                limit,
                Jsonb(data.settings.model_dump())
                if "settings" in data.model_fields_set
                else None,
                key_id,
            ),
        )
        audit(c, "Edited key", key_id)
    return {"updated": True}


def revoke(key_id: int):
    with db() as c:
        if not c.execute(
            "UPDATE access_keys SET active=false,version=version+1 WHERE id=%s AND active",
            (key_id,),
        ).rowcount:
            raise HTTPException(404, "Active key not found")
        audit(c, "Revoked key", key_id)
    return {"revoked": True}


def rotate(key_id, version):
    key = "sk-aig-" + secrets.token_urlsafe(32)
    with db() as c:
        if not c.execute(
            "UPDATE access_keys SET digest=%s,prefix=%s,version=version+1 WHERE id=%s AND active AND version=%s RETURNING id",
            (hashlib.sha256(key.encode()).hexdigest(), key[:14], key_id, version),
        ).fetchone():
            raise HTTPException(409, "Key changed or revoked. Refresh before retrying.")
        audit(c, "Rotated key", key_id)
    return JSONResponse(
        {"key": key, "id": key_id}, headers={"Cache-Control": "no-store"}
    )

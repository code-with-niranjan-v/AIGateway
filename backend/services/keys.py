import hashlib
import secrets

from fastapi import HTTPException

from backend.storage import db

from .audit import record
from .pricing import prices


def lookup(c, token):
    row = c.execute(
        "SELECT * FROM access_keys WHERE digest=%s AND active AND NOT paused FOR UPDATE",
        (hashlib.sha256(token.encode()).hexdigest(),),
    ).fetchone()
    if not row:
        raise HTTPException(401, "Invalid, paused or revoked key")
    return row


def generate():
    token = "sk-aig-" + secrets.token_urlsafe(32)
    return token, hashlib.sha256(token.encode()).hexdigest()


def validate(policy):
    if policy.model not in prices:
        raise HTTPException(400, "Unknown model")
    return policy.cents * 10**7


def issue(data):
    budget = validate(data)
    key, digest = generate()
    with db() as c:
        if not c.execute(
            "SELECT id FROM members WHERE id=%s", (data.member,)
        ).fetchone():
            raise HTTPException(404, "User not found")
        row = c.execute(
            """INSERT INTO access_keys(member,digest,prefix,model,budget,quota,name)
              VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
            (data.member, digest, key[:14], data.model, budget, data.quota, data.name),
        ).fetchone()
        record(c, "Key issued", row["id"], **data.model_dump())
    return {"key": key}


def lock(c, key_id, version):
    key = c.execute(
        "SELECT * FROM access_keys WHERE id=%s FOR UPDATE", (key_id,)
    ).fetchone()
    if not key:
        raise HTTPException(404, "Key not found")
    if not key["active"]:
        raise HTTPException(409, "Key already revoked")
    if version is not None and version != key["version"]:
        raise HTTPException(
            409, "Key changed. Close this window and refresh before retrying."
        )
    return key


def update(key_id, data):
    budget = validate(data)
    with db() as c:
        key = lock(c, key_id, data.version)
        if key["spent"] > budget or key["used"] > data.quota:
            raise HTTPException(
                409, "Limits must cover existing usage and pending reservations."
            )
        c.execute(
            """UPDATE access_keys SET name=%s, model=%s,budget=%s,quota=%s,paused=%s,
                  version=version+1 WHERE id=%s""",
            (data.name, data.model, budget, data.quota, data.paused, key_id),
        )
        record(c, "Key updated", key_id, **data.model_dump())
    return {"updated": True}


def rotate(key_id, version):
    token, digest = generate()
    with db() as c:
        key = lock(c, key_id, version)
        c.execute(
            "UPDATE access_keys SET digest=%s,prefix=%s,version=version+1 WHERE id=%s",
            (digest, token[:14], key_id),
        )
        record(c, "Key rotated", key_id, name=key["name"])
    return {"key": token}


def revoke(key_id, version):
    with db() as c:
        key = lock(c, key_id, version)
        c.execute(
            "UPDATE access_keys SET active=false,version=version+1 WHERE id=%s",
            (key_id,),
        )
        record(c, "Key revoked", key_id, name=key["name"])
    return {"revoked": True}

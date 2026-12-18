import hashlib
import os
import secrets
from pathlib import Path
from typing import Annotated, Literal

import httpx
import psycopg
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

app = FastAPI()
# Nano-USD per token, standard text pricing. Verify against the provider before use.
prices = {"gpt-4o-mini": (150, 600), "gpt-4.1-mini": (400, 1600)}
router = "http://127.0.0.1:20128/v1"
admin_token = Path(".local/admin").read_text().strip()
dsn = os.getenv("DATABASE_URL")
if not dsn:
    import pgserver
    postgres = pgserver.get_server(".local/db")
    dsn = postgres.get_uri()


def db():
    return psycopg.connect(dsn, row_factory=dict_row)


with db() as conn:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS teams(id serial PRIMARY KEY, name text UNIQUE NOT NULL);
        CREATE TABLE IF NOT EXISTS members(id serial PRIMARY KEY, name text NOT NULL,
            team int REFERENCES teams NOT NULL, UNIQUE(team,name));
        CREATE TABLE IF NOT EXISTS access_keys(
            id serial PRIMARY KEY, member int REFERENCES members NOT NULL,
            digest text UNIQUE NOT NULL, prefix text NOT NULL, model text NOT NULL,
            budget bigint NOT NULL, quota bigint NOT NULL, spent bigint DEFAULT 0,
            used bigint DEFAULT 0, active boolean DEFAULT true);
    """)


@app.exception_handler(HTTPException)
async def error(request, exc):
    return JSONResponse({"error": {"message": exc.detail, "type": "gateway_error"}},
                        status_code=exc.status_code)


def bearer(request: Request):
    auth = request.headers.get("authorization", "")
    if not auth.startswith("Bearer ") or not auth[7:]:
        raise HTTPException(401, "Bearer key required")
    return auth[7:]


def admin(token=Depends(bearer)):
    if not secrets.compare_digest(token.encode(), admin_token.encode()):
        raise HTTPException(401, "Invalid admin token")


manage = [Depends(admin)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class Team(BaseModel):
    name: Name


class Member(Team):
    team: int


class Policy(BaseModel):
    member: int
    model: str
    cents: int = Field(gt=0, le=100000000)
    quota: int = Field(gt=0, le=10**12)


@app.get("/api/state", dependencies=manage)
def state():
    with db() as c:
        return dict(teams=c.execute("SELECT * FROM teams ORDER BY name").fetchall(),
                    members=c.execute("SELECT * FROM members ORDER BY name").fetchall(),
                    keys=c.execute("""SELECT id,member,prefix,model,budget,quota,spent,used,active
                                      FROM access_keys ORDER BY id DESC""").fetchall(),
                    models=list(prices))


def insert(sql, params):
    try:
        with db() as c:
            return c.execute(sql + " RETURNING id", params).fetchone()
    except psycopg.IntegrityError:
        raise HTTPException(409, "Duplicate name or missing team or member")


@app.post("/api/teams", dependencies=manage)
def team(data: Team):
    return insert("INSERT INTO teams(name) VALUES (%s)", (data.name,))


@app.post("/api/members", dependencies=manage)
def member(data: Member):
    return insert("INSERT INTO members(name,team) VALUES (%s,%s)", (data.name, data.team))


@app.post("/api/keys", dependencies=manage)
def issue(data: Policy):
    if data.model not in prices:
        raise HTTPException(400, "Unknown model")
    key = "sk-aig-" + secrets.token_urlsafe(32)
    insert("""INSERT INTO access_keys(member,digest,prefix,model,budget,quota)
              VALUES (%s,%s,%s,%s,%s,%s)""",
           (data.member, hashlib.sha256(key.encode()).hexdigest(), key[:14],
            data.model, data.cents * 10**7, data.quota))
    return JSONResponse({"key": key}, headers={"Cache-Control": "no-store"})


@app.delete("/api/keys/{key_id}", dependencies=manage)
def revoke(key_id: int):
    with db() as c:
        c.execute("UPDATE access_keys SET active=false WHERE id=%s", (key_id,))
    return {"revoked": True}


def lookup(c, token):
    row = c.execute("SELECT * FROM access_keys WHERE digest=%s AND active FOR UPDATE",
                    (hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
    if not row:
        raise HTTPException(401, "Invalid or revoked key")
    return row


@app.get("/v1/models")
def models(token=Depends(bearer)):
    with db() as c:
        model = lookup(c, token)["model"]
    return {"object": "list", "data": [{"id": model, "object": "model", "owned_by": "openai"}]}


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["system", "user", "assistant"]
    content: str = Field(max_length=100000)


class Chat(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: str
    messages: list[Message] = Field(min_length=1, max_length=100)
    max_tokens: int = Field(default=512, ge=1, le=4096)
    stream: Literal[False] = False
    temperature: float | None = Field(default=None, ge=0, le=2)


def charge(c, key_id, tokens, cost):
    c.execute("UPDATE access_keys SET used=used+%s, spent=spent+%s WHERE id=%s",
              (tokens, cost, key_id))


@app.post("/v1/chat/completions")
def chat(data: Chat, token=Depends(bearer)):
    # Reserve under row lock, then release the lock before network I/O.
    with db() as c:
        key = lookup(c, token)
        if data.model != key["model"] or data.model not in prices:
            raise HTTPException(403, "Model not permitted")
        incoming, outgoing = prices[data.model]
        bound = 16 + sum(len(m.content.encode()) + 16 for m in data.messages)
        tokens = bound + data.max_tokens
        cost = bound * incoming + data.max_tokens * outgoing
        if key["used"] + tokens > key["quota"] or key["spent"] + cost > key["budget"]:
            raise HTTPException(429, "Request exceeds available budget or token quota")
        secret = Path(".local/router-key")
        upstream = os.getenv("OMNIROUTE_API_KEY") or (secret.read_text().strip() if secret.exists() else "")
        if not upstream:
            raise HTTPException(503, "Configure the internal OmniRoute key")
        charge(c, key["id"], tokens, cost)

    body = data.model_dump(exclude_none=True)
    body["model"] = "openai/" + data.model
    try:
        response = httpx.post(router + "/chat/completions", json=body,
                              headers={"Authorization": "Bearer " + upstream},
                              timeout=120, trust_env=False)
        if 400 <= response.status_code < 500 and response.status_code != 408:
            with db() as c:
                charge(c, key["id"], -tokens, -cost)
            raise HTTPException(502, f"OmniRoute rejected request ({response.status_code})")
        response.raise_for_status()
        result = response.json()
        prompt = result["usage"]["prompt_tokens"]
        output = result["usage"]["completion_tokens"]
        if any(type(n) is not int or n < 0 for n in (prompt, output)) or not result["choices"]:
            raise ValueError
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        raise HTTPException(502, "Uncertain upstream usage. Reservation retained for review.")
    with db() as c:
        charge(c, key["id"], prompt + output - tokens, prompt * incoming + output * outgoing - cost)
    result["model"] = data.model
    return result


app.mount("/", StaticFiles(directory="dist", html=True))

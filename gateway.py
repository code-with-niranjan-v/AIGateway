import hashlib
import os
import secrets
from pathlib import Path
from typing import Annotated
from chat import Chat
from settings import Settings
from psycopg.types.json import Jsonb
from streaming import relay

import httpx
import psycopg
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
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
        ALTER TABLE access_keys ADD COLUMN IF NOT EXISTS allow_tools boolean NOT NULL DEFAULT true;
        ALTER TABLE access_keys ADD COLUMN IF NOT EXISTS max_tool_rounds integer
            CHECK (max_tool_rounds > 0);
        ALTER TABLE access_keys ADD COLUMN IF NOT EXISTS settings jsonb NOT NULL DEFAULT '{}';
        ALTER TABLE access_keys ADD COLUMN IF NOT EXISTS version int NOT NULL DEFAULT 1;
    """)


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    # Do not echo prompts, tool payloads or credentials in validation errors.
    issues = []
    for item in exc.errors():
        field = ".".join(str(part) for part in item["loc"] if part != "body")
        message = "Unsupported field" if item["type"] == "extra_forbidden" else item["msg"]
        issues.append({"field":field or "request","message":message})
    message = "; ".join(f"{issue['field']}: {issue['message']}" for issue in issues[:5])
    return JSONResponse({"error":{"type":"invalid_request_error","message":message,
                                  "param":issues[0]["field"]}}, status_code=422)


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
    model_config = ConfigDict(extra='forbid')
    settings: Settings = Field(default_factory=Settings)
    allow_tools: bool = True
    max_tool_rounds: int | None = Field(default=None, ge=1, le=2147483647, strict=True)
    model: str
    cents: int = Field(gt=0, le=100000000)
    quota: int = Field(gt=0, le=10**12)


class KeyCreate(Policy):
    member: int


class KeyEdit(Policy):
    version: int
    allow_tools: bool


@app.get("/api/state", dependencies=manage)
def state():
    with db() as c:
        return dict(teams=c.execute("SELECT * FROM teams ORDER BY name").fetchall(),
                    members=c.execute("SELECT * FROM members ORDER BY name").fetchall(),
                    keys=c.execute("""SELECT id,member,prefix,model,budget,quota,spent,used,active,version,allow_tools,max_tool_rounds,settings
                                      FROM access_keys ORDER BY id DESC""").fetchall(),
                    models=list(prices), defaults=Settings())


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
def issue(data: KeyCreate):
    if data.model not in prices:
        raise HTTPException(400, "Unknown model")
    key = "sk-aig-" + secrets.token_urlsafe(32)
    insert("""INSERT INTO access_keys(member,digest,prefix,model,budget,quota,allow_tools,max_tool_rounds,settings)
              VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
           (data.member, hashlib.sha256(key.encode()).hexdigest(), key[:14],
            data.model, data.cents * 10**7, data.quota, data.allow_tools, data.max_tool_rounds, Jsonb(data.settings.model_dump())))
    return JSONResponse({"key": key}, headers={"Cache-Control": "no-store"})


@app.put("/api/keys/{key_id}", dependencies=manage)
def edit_key(key_id: int, data: KeyEdit):
    if data.model not in prices:
        raise HTTPException(400, "Unknown model")
    budget = data.cents * 10**7
    with db() as c:
        row = c.execute("""SELECT used,spent,active,version,max_tool_rounds FROM access_keys
                           WHERE id=%s FOR UPDATE""", (key_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Key not found")
        if not row["active"] or row["version"] != data.version:
            raise HTTPException(409, "Key changed or revoked. Close and refresh before retrying.")
        if row["used"] > data.quota or row["spent"] > budget:
            raise HTTPException(409, "Limits must cover usage and pending requests")
        limit = (data.max_tool_rounds if "max_tool_rounds" in data.model_fields_set
                 else row["max_tool_rounds"])
        c.execute("""UPDATE access_keys SET model=%s,budget=%s,quota=%s,
                     allow_tools=%s,max_tool_rounds=%s,settings=COALESCE(%s,settings),version=version+1 WHERE id=%s""",
                  (data.model,budget,data.quota,data.allow_tools,limit,
                   Jsonb(data.settings.model_dump()) if "settings" in data.model_fields_set else None,key_id))
    return {"updated": True}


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
        key = lookup(c, token)
        model = key["model"]
    return {"object": "list", "data": [{"id": model, "object": "model", "owned_by": "openai", "capabilities": {"tool_calling": key["allow_tools"], "max_tool_rounds":key["max_tool_rounds"], **Settings(**key["settings"]).model_dump()}}]}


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
        if data.uses_tools() and not key["allow_tools"]:
            raise HTTPException(403, "Tool calling disabled for this key")
        settings = Settings(**key["settings"])
        data = settings.apply(data)
        limit = key["max_tool_rounds"]
        if limit is not None and data.tools and data.tool_rounds() >= limit:
            # Keep the history and results, but request a final answer without more calls.
            data = data.model_copy(update={"tool_choice": "none", "parallel_tool_calls": None})
        bound = data.input_bound()
        settings.check("max_input_tokens", bound)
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
    for message in body["messages"]:
        if "tool_calls" in message:
            message.setdefault("content", None)
    body["model"] = "openai/" + data.model

    def check_status(response):
        if 400 <= response.status_code < 500 and response.status_code != 408:
            with db() as c:
                charge(c, key["id"], -tokens, -cost)
            raise HTTPException(502, f"OmniRoute rejected request ({response.status_code})")
        response.raise_for_status()

    def settle(usage):
        if not isinstance(usage, dict):
            raise ValueError
        prompt, output = usage.get("prompt_tokens"), usage.get("completion_tokens")
        if any(type(n) is not int or n < 0 for n in (prompt, output)):
            raise ValueError
        with db() as c:
            charge(c, key["id"], prompt + output - tokens, prompt * incoming + output * outgoing - cost)

    url = router + "/chat/completions"
    headers = {"Authorization": "Bearer " + upstream}
    try:
        if data.stream:
            return relay(url, headers, body, data.model, settle, check_status, settings)
        response = httpx.post(url, json=body, headers=headers, timeout=settings.timeout_seconds, trust_env=False)
        check_status(response)
        result = response.json()
        if not result["choices"]:
            raise ValueError
        settle(result["usage"])
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        raise HTTPException(502, "Uncertain upstream usage. Reservation retained for review.")
    for choice in result["choices"]:
        calls = (choice.get("message") or {}).get("tool_calls") or []
        if settings.max_parallel_calls and len(calls) > settings.max_parallel_calls:
            raise HTTPException(502, "Provider exceeded the configured parallel call limit")
    result["model"] = data.model
    return result


app.mount("/", StaticFiles(directory="dist", html=True))

import re
from decimal import ROUND_CEILING, Decimal, InvalidOperation

import httpx
from fastapi import HTTPException

from backend.services.audit import audit
from backend.services.omniroute import router, router_key
from backend.storage import db
from backend.services.providers import require_enabled


def rate(pricing, field, token_field):
    # OmniRoute input/output are USD per million. OpenRouter-style
    # prompt/completion are USD per token. Round up to whole nano-USD.
    try:
        value = (
            Decimal(str(pricing[field])) * 1000
            if field in pricing
            else Decimal(str(pricing[token_field])) * 10**9
        )
        if value.is_finite() and 0 < value <= 100000000:
            return int(value.to_integral_value(rounding=ROUND_CEILING))
    except (InvalidOperation, KeyError, TypeError, ValueError):
        pass
    return None


def discover(provider):
    with db() as c:
        require_enabled(c, provider)
    try:
        response = httpx.get(
            router + "/models",
            headers={"Authorization": "Bearer " + router_key()},
            timeout=20,
            trust_env=False,
        )
        response.raise_for_status()
        rows = response.json()["data"]
        if not isinstance(rows, list):
            raise ValueError
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        raise HTTPException(
            502,
            "Could not load the OmniRoute model list. Check the local service and retry.",
        ) from None
    found = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            continue
        name = row["id"]
        if "/" in name:
            prefix, name = name.split("/", 1)
            if prefix != provider and row.get("owned_by") != provider:
                continue
        elif row.get("owned_by") != provider:
            continue
        if "/" in name and provider in ("openai", "bedrock"):
            continue
        if len(name) > 256 or not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9_.:-]*(?:/[A-Za-z0-9][A-Za-z0-9_.:-]*)*", name
        ):
            continue
        endpoints = row.get("supported_endpoints") or row.get("supportedEndpoints")
        if endpoints and (
            not isinstance(endpoints, list)
            or not any(
                e in endpoints
                for e in (
                    "chat",
                    "chat/completions",
                    "/chat/completions",
                    "/v1/chat/completions",
                )
            )
        ):
            continue
        if row.get("type") in (
            "embedding",
            "embeddings",
            "image",
            "audio",
            "video",
            "rerank",
            "moderation",
        ):
            continue
        pricing = row.get("pricing")
        if not isinstance(pricing, dict):
            pricing = {}
        found[name] = dict(
            model=name,
            input_rate=rate(pricing, "input", "prompt"),
            output_rate=rate(pricing, "output", "completion"),
        )
    return [found[k] for k in sorted(found)]


def add_models(provider, items):
    available = {row["model"] for row in discover(provider)}
    if any(item.model not in available for item in items):
        raise HTTPException(
            409, "Model unavailable for this provider. Refresh the list."
        )
    with db() as c:
        require_enabled(c, provider)
        for item in items:
            inserted = c.execute(
                """INSERT INTO gateway_models(model,provider,input_rate,output_rate)
                VALUES (%s,%s,%s,%s) ON CONFLICT(model) DO NOTHING""",
                (item.model, provider, item.input_rate, item.output_rate),
            )
            if not inserted.rowcount:
                raise HTTPException(
                    409, "Model ID already registered. Refresh the console."
                )
            audit(c, "Added model", provider + "/" + item.model)
    return {"added": len(items)}

import os
from pathlib import Path

import httpx
from fastapi import HTTPException

from backend.models.chat import Chat
from backend.storage import db

from .keys import lookup
from .pricing import prices
from .usage import reserve, settle

upstream_url = "http://127.0.0.1:20128/v1"


def chat(data: Chat, token):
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
        upstream = os.getenv("OMNIROUTE_API_KEY") or (
            secret.read_text().strip() if secret.exists() else ""
        )
        if not upstream:
            raise HTTPException(503, "Configure the internal OmniRoute key")
        request_id = reserve(c, key, tokens, cost)

    body = data.model_dump(exclude_none=True)
    body["model"] = "openai/" + data.model
    try:
        response = httpx.post(
            upstream_url + "/chat/completions",
            json=body,
            headers={"Authorization": "Bearer " + upstream},
            timeout=120,
            trust_env=False,
        )
        if 400 <= response.status_code < 500 and response.status_code != 408:
            with db() as c:
                settle(c, request_id, "rejected", 0, 0)
            raise HTTPException(
                502, f"OmniRoute rejected request ({response.status_code})"
            )
        response.raise_for_status()
        result = response.json()
        prompt = result["usage"]["prompt_tokens"]
        output = result["usage"]["completion_tokens"]
        if (
            any(type(n) is not int or n < 0 for n in (prompt, output))
            or not result["choices"]
        ):
            raise ValueError
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        with db() as c:
            settle(c, request_id, "review", tokens, cost)
        raise HTTPException(
            502, "Uncertain upstream usage. Reservation retained for review."
        )
    with db() as c:
        settle(
            c,
            request_id,
            "completed",
            prompt + output,
            prompt * incoming + output * outgoing,
        )
    result["model"] = data.model
    return result

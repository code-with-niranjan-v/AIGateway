import hashlib

import httpx
from fastapi import HTTPException

from backend.models.chat import Chat
from backend.models.settings import Settings
from backend.services.chat_logs import ChatLog
from backend.services.omniroute import router, router_key
from backend.services.pricing import check_provider
from backend.services.reasoning import (
    expose_reasoning,
    provider_body,
    provider_settings,
)
from backend.services.request_errors import diagnostic, record_error, upstream_error
from backend.services.streaming import relay
from backend.services.token_count import count_input, count_region
from backend.services.tool_names import map_tools, restore_names
from backend.storage import db


def lookup(c, token):
    row = c.execute(
        "SELECT * FROM access_keys WHERE digest=%s AND active FOR UPDATE",
        (hashlib.sha256(token.encode()).hexdigest(),),
    ).fetchone()
    if not row:
        raise HTTPException(401, "Invalid or revoked key")
    return row


def models(token):
    with db() as c:
        key = lookup(c, token)
        model = key["model"]
        entry = check_provider(c, model)
    return {
        "object": "list",
        "data": [
            {
                "id": model,
                "object": "model",
                "owned_by": entry["provider"],
                "capabilities": {
                    "tool_calling": key["allow_tools"],
                    "max_tool_rounds": key["max_tool_rounds"],
                    **Settings(**key["settings"]).model_dump(),
                },
            }
        ],
    }


def charge(c, key_id, tokens, cost):
    c.execute(
        "UPDATE access_keys SET used=used+%s, spent=spent+%s WHERE id=%s",
        (tokens, cost, key_id),
    )


def chat(data: Chat, token):
    payload = {"messages": [m.model_dump(exclude_none=True) for m in data.messages]}
    if data.tools:
        payload["tools"] = [t.function.name for t in data.tools]
    log = ChatLog(data.model, data.stream, payload)
    try:
        response = _chat(data, token, log)
    except HTTPException as exc:
        log.finish(str(exc.detail))
        raise
    except Exception:
        log.finish("Internal gateway error")
        raise
    if not data.stream:
        log.finish()
    return response


def _chat(data, token, log):
    # Reserve under row lock, then release the lock before network I/O.
    with db() as c:
        key = lookup(c, token)
        log.key_id = key["id"]
        if data.model != key["model"]:
            raise HTTPException(403, "Model not permitted")
        entry = check_provider(c, data.model)
        log.provider = entry["provider"]
        incoming, outgoing = entry["input_rate"], entry["output_rate"]
        if data.uses_tools() and not key["allow_tools"]:
            raise HTTPException(403, "Tool calling disabled for this key")
        settings = Settings(**key["settings"])
        data = provider_settings(settings.apply(data), entry["provider"])
        limit = key["max_tool_rounds"]
        if limit is not None and data.tools and data.tool_rounds() >= limit:
            # Keep the history and results, but request a final answer without more calls.
            data = data.model_copy(
                update={"tool_choice": "none", "parallel_tool_calls": None}
            )
        data, reverse = map_tools(data)
        bound = data.input_bound()
        region = count_region(key, entry, data, bound, settings)
        if region and key["spent"] < key["budget"] and key["used"] < key["quota"]:
            # Release locks during AWS I/O. Revalidate authorization and read
            # the latest reservations before computing the output allowance.
            c.commit()
            counted = count_input(data, region)
            current = lookup(c, token)
            if (
                current["version"] != key["version"]
                or check_provider(c, data.model) != entry
            ):
                raise HTTPException(
                    409,
                    "Key or model changed during token counting. Retry the request.",
                )
            key = current
            if counted is not None:
                bound = counted
        settings.check("max_input_tokens", bound)
        # Under the key lock, include concurrent reservations in both limits.
        if key["dynamic_mode"]:
            remaining_tokens = key["quota"] - key["used"] - bound
            remaining_budget = key["budget"] - key["spent"] - bound * incoming
            allowed = min(
                data.max_tokens, remaining_tokens, remaining_budget // outgoing
            )
            if allowed < min(data.max_tokens, key["min_output_tokens"]):
                raise HTTPException(
                    429, "Insufficient budget or quota for the input and minimum output"
                )
            data = data.model_copy(update={"max_tokens": allowed})
        tokens = bound + data.max_tokens
        cost = bound * incoming + data.max_tokens * outgoing
        if key["used"] + tokens > key["quota"] or key["spent"] + cost > key["budget"]:
            raise HTTPException(429, "Request exceeds available budget or token quota")
        upstream = router_key()
        charge(c, key["id"], tokens, cost)

        request_id = c.execute(
            "INSERT INTO console_requests(key_id,model,tokens,cost) VALUES(%s,%s,%s,%s) RETURNING id",
            (key["id"], data.model, tokens, cost),
        ).fetchone()["id"]

    log.request_id = request_id
    body = provider_body(data, entry["provider"])
    for message in body["messages"]:
        if "tool_calls" in message:
            message.setdefault("content", None)
    body["model"] = entry["provider"] + "/" + data.model

    def report(message, status=None):
        record_error(request_id, message, status)

    def check_status(response):
        if response.is_success:
            return
        message = upstream_error(response, body)
        if 400 <= response.status_code < 500 and response.status_code != 408:
            with db() as c:
                charge(c, key["id"], -tokens, -cost)
                c.execute(
                    "UPDATE console_requests SET status='Rejected',tokens=0,cost=0,upstream_status=%s,error_message=%s WHERE id=%s",
                    (response.status_code, message, request_id),
                )
            raise HTTPException(
                502, f"OmniRoute rejected request ({response.status_code})"
            )
        report(message, response.status_code)
        raise HTTPException(
            502, "Uncertain upstream usage. Reservation retained for review."
        )

    def settle(usage):
        if not isinstance(usage, dict):
            raise ValueError
        prompt, output = usage.get("prompt_tokens"), usage.get("completion_tokens")
        if any(type(n) is not int or n < 0 for n in (prompt, output)):
            raise ValueError
        with db() as c:
            charge(
                c,
                key["id"],
                prompt + output - tokens,
                prompt * incoming + output * outgoing - cost,
            )
            c.execute(
                "UPDATE console_requests SET status='Settled',tokens=%s,cost=%s WHERE id=%s",
                (prompt + output, prompt * incoming + output * outgoing, request_id),
            )

    url = router + "/chat/completions"
    headers = {"Authorization": "Bearer " + upstream}
    try:
        if data.stream:
            return relay(
                url,
                headers,
                body,
                data.model,
                settle,
                check_status,
                settings,
                report,
                log,
                reverse,
            )
        response = httpx.post(
            url,
            json=body,
            headers=headers,
            timeout=settings.timeout_seconds,
            trust_env=False,
        )
        check_status(response)
        result = response.json()
        if isinstance(result, dict) and result.get("error") is not None:
            report(
                diagnostic(result, body, "OmniRoute returned an error."),
                response.status_code,
            )
            raise HTTPException(
                502, "OmniRoute returned an error. Reservation retained."
            )
        if not result["choices"]:
            raise ValueError
        for choice in result["choices"]:
            restore_names(choice.get("message"), reverse)
        log.response = result["choices"]
        settle(result["usage"])
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        if isinstance(exc, httpx.TimeoutException):
            report("Timed out waiting for OmniRoute.")
        elif isinstance(exc, httpx.HTTPError):
            report("Could not complete the connection to OmniRoute.")
        else:
            report("OmniRoute returned an invalid response or missing usage data.")
        raise HTTPException(
            502, "Uncertain upstream usage. Reservation retained for review."
        )
    for choice in result["choices"]:
        expose_reasoning(choice, "message")
        calls = (choice.get("message") or {}).get("tool_calls") or []
        if settings.max_parallel_calls and len(calls) > settings.max_parallel_calls:
            report("Provider exceeded the configured parallel call limit.")
            raise HTTPException(
                502, "Provider exceeded the configured parallel call limit"
            )
    result["model"] = data.model
    return result

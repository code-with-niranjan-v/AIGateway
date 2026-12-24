"""Relay OpenAI SSE events without interpreting or executing tool arguments."""

import json
from contextlib import ExitStack

import httpx
from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

from backend.services.reasoning import expose_reasoning
from backend.services.request_errors import diagnostic


def events(response, model, show_usage, settle, settings, report, body):
    failure = "Incomplete OmniRoute stream."
    usage = None
    try:
        for line in response.iter_lines():
            if not line.startswith("data:"):
                continue
            raw = line[5:].strip()
            if raw == "[DONE]":
                if usage is not None:
                    settle(usage)
                else:
                    report("OmniRoute finished streaming without usage data.")
                yield "data: [DONE]\n\n"
                return
            chunk = json.loads(raw)
            if not isinstance(chunk, dict) or "error" in chunk:
                failure = diagnostic(chunk, body, "OmniRoute returned a stream error.")
                break
            for choice in chunk.get("choices", []):
                expose_reasoning(choice, "delta")
                calls = (choice.get("delta") or {}).get("tool_calls") or []
                limit = settings.max_parallel_calls
                if limit and any(
                    call.get("index", i) >= limit for i, call in enumerate(calls)
                ):
                    report("Provider exceeded the configured parallel call limit.")
                    yield 'data: {"error":{"message":"Provider exceeded parallel call limit. Reservation retained.","type":"gateway_error"}}\n\n'
                    return
            if "model" in chunk:
                chunk["model"] = model
            if chunk.get("usage") is not None:
                usage = chunk["usage"]
            if not show_usage:
                chunk.pop("usage", None)
                if chunk.get("choices") == []:
                    continue
            yield f"data: {json.dumps(chunk)}\n\n"
    except httpx.TimeoutException:
        failure = "OmniRoute timed out during streaming."
    except (httpx.HTTPError, ValueError, TypeError, AttributeError):
        pass
    report(failure)
    # An incomplete stream may already have incurred a charge.
    yield 'data: {"error":{"message":"Incomplete OmniRoute stream. Reservation retained.","type":"gateway_error"}}\n\n'


def relay(url, headers, body, model, settle, check_status, settings, report):
    options = body.setdefault("stream_options", {})
    show_usage = options.get("include_usage", False)
    options["include_usage"] = True
    stack = ExitStack()
    try:
        response = stack.enter_context(
            httpx.stream(
                "POST",
                url,
                headers=headers,
                json=body,
                timeout=settings.timeout_seconds,
                trust_env=False,
            )
        )
        check_status(response)
        if "text/event-stream" not in response.headers.get("content-type", ""):
            report("OmniRoute did not return an event stream.")
            raise HTTPException(
                502, "OmniRoute did not return an event stream. Reservation retained."
            )
    except Exception:
        stack.close()
        raise

    def generate():
        with stack:
            yield from events(
                response, model, show_usage, settle, settings, report, body
            )

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        background=BackgroundTask(stack.close),
    )

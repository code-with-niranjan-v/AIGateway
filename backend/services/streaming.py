"""Relay OpenAI SSE events without interpreting or executing tool arguments."""

import json
from contextlib import ExitStack

import httpx
from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

from backend.services.tool_names import StreamNames
from backend.services.reasoning import expose_reasoning
from backend.services.request_errors import stream_failure


def events(response, model, show_usage, settle, settings, report, body, log, reverse):
    names = StreamNames(reverse)
    failure = "Incomplete OmniRoute stream."
    usage = None
    status = None
    public = None
    event = ""
    try:
        for line in response.iter_lines():
            if not line:
                event = ""
            if line.startswith("event:"):
                event = line[6:].strip()
            if not line.startswith("data:"):
                continue
            raw = line[5:].strip()
            if not raw:
                continue
            if raw == "[DONE]":
                if usage is not None:
                    settle(usage)
                else:
                    report("OmniRoute finished streaming without usage data.")
                for index in {key[0] for key in names.pending}:
                    remaining = [
                        {"index": index, "delta": {"tool_calls": names.flush(index)}}
                    ]
                    log.capture(remaining)
                    yield (
                        "data: "
                        + json.dumps({"model": model, "choices": remaining})
                        + "\n\n"
                    )
                log.finish()
                yield "data: [DONE]\n\n"
                return
            chunk = json.loads(raw)
            if not isinstance(chunk, dict):
                failure = "Unexpected OmniRoute stream format."
                break
            if chunk.get("error") is None:
                chunk.pop("error", None)
            choices = chunk.get("choices") or []
            if "error" in chunk or event == "error" or chunk.get("type") == "error":
                failure, status, public = stream_failure(chunk, body)
                break
            failed = next(
                (
                    choice
                    for choice in choices
                    if choice.get("error") or choice.get("finish_reason") == "error"
                ),
                None,
            )
            if failed is not None:
                failure, status, public = stream_failure(
                    {"error": failed.get("error") or {}}, body
                )
                break
            names.restore(choices)
            log.capture(choices)
            for choice in choices:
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
    report(failure, status)
    # Don't repeat the provider message in the developer response.
    prefix = f"Upstream HTTP {status}. " if status else ""
    summary = public or failure
    error = {
        "type": "gateway_error",
        "message": f"{prefix}{summary} Reservation retained. See Request history.",
    }
    yield "data: " + json.dumps({"error": error}) + "\n\n"


def relay(
    url, headers, body, model, settle, check_status, settings, report, log, reverse
):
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
        try:
            with stack:
                yield from events(
                    response,
                    model,
                    show_usage,
                    settle,
                    settings,
                    report,
                    body,
                    log,
                    reverse,
                )
        finally:
            log.finish("Stream interrupted")

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        background=BackgroundTask(stack.close),
    )

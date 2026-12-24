"""Extract bounded diagnostics without storing raw provider payloads."""

import json
import re
from http import HTTPStatus

import httpx

from backend.storage import db


def record_error(request_id, message, status=None):
    with db() as c:
        c.execute(
            "UPDATE console_requests SET upstream_status=%s,error_message=%s WHERE id=%s",
            (status, message, request_id),
        )


def private_values(value):
    if isinstance(value, dict):
        for key, item in value.items():
            if key in {
                "content",
                "text",
                "description",
                "arguments",
                "refusal",
                "reasoning_content",
                "reasoning",
                "thinking",
            } and isinstance(item, str):
                yield item
            elif isinstance(item, (dict, list)):
                yield from private_values(item)
    elif isinstance(value, list):
        for item in value:
            yield from private_values(item)


def diagnostic(payload, body, fallback):
    if not isinstance(payload, dict):
        return fallback
    error = payload.get("error", payload)
    message = error.get("message") if isinstance(error, dict) else error
    if not isinstance(message, str) or not message.strip():
        return fallback
    # Groq often appends a help URL to its rate-limit message.
    message = re.sub(r"https?://\S+", "[link omitted]", message, flags=re.I)
    # Drop sensitive diagnostics entirely, including provider echoes of user data.
    if re.search(
        r"(?i)bearer\s|authorization|api[ _-]?key|password|secret|sk-|gsk_|access[ _-]?token|failed_generation|<tool_call>|[\x00\ud800-\udfff]|[a-z0-9_-]{40,}",
        message,
    ):
        return fallback
    text = " ".join(message.split())
    for value in private_values(body):
        part = " ".join(value.split())
        if part and part.casefold() in text.casefold():
            return fallback
    return text[:597] + "..." if len(text) > 600 else text


def upstream_error(response, body):
    status = response.status_code
    try:
        reason = HTTPStatus(status).phrase
    except ValueError:
        reason = "Upstream error"
    fallback = f"OmniRoute returned {reason}. No further safe details available."
    # Streaming responses have not been read when HTTP headers arrive.
    try:
        raw = bytearray()
        for chunk in response.iter_bytes():
            if len(raw) + len(chunk) > 65536:
                return fallback
            raw.extend(chunk)
        return diagnostic(json.loads(raw), body, fallback)
    except (ValueError, RecursionError, httpx.HTTPError, httpx.StreamError):
        return fallback


def stream_failure(chunk, body):
    """Interpret provider errors delivered after HTTP headers were sent."""
    error = chunk.get("error") or chunk
    details = error if isinstance(error, dict) else {}
    status = (
        details.get("status")
        or details.get("statusCode")
        or chunk.get("status")
        or chunk.get("statusCode")
        or details.get("code")
    )
    if isinstance(status, str) and re.fullmatch(r"[45][0-9]{2}", status):
        status = int(status)
    if type(status) is not int or not 400 <= status <= 599:
        status = None
    # Only expose known categories to clients. Provider text can include secrets.
    category = {
        400: "Invalid provider request. Check the model and reasoning settings.",
        401: "Provider authentication failed.",
        402: "Check provider billing and credits.",
        403: "Provider access denied. Check model and streaming permissions.",
        404: "Provider model or endpoint unavailable.",
        406: "Model unsupported by provider.",
        410: "Provider retired this model.",
        429: "Provider rate limit reached.",
        499: "Client disconnected.",
        500: "Upstream server error. Check OmniRoute logs.",
        502: "OmniRoute could not complete the upstream stream. Check OmniRoute logs.",
        503: "Provider unavailable.",
        504: "Upstream request timed out.",
    }
    # OmniRoute commits HTTP 200 before some failures. Use its published
    # identifiers to explain the failure without inventing an HTTP status.
    codes = {
        "bad_request": 400,
        "invalid_request_error": 400,
        "invalid_api_key": 401,
        "invalid_authentication": 401,
        "authentication_error": 401,
        "payment_required": 402,
        "billing_error": 402,
        "insufficient_user_quota": 402,
        "permission_denied": 403,
        "permission_error": 403,
        "model_not_found": 404,
        "model_not_supported": 406,
        "model_shutdown": 410,
        "rate_limit_exceeded": 429,
        "model_cooldown": 429,
        "rate_limit_error": 429,
        "client_disconnected": 499,
        "internal_server_error": 500,
        "server_error": 500,
        "bad_gateway": 502,
        "stream_error": 502,
        "provider_circuit_open": 503,
        "service_unavailable": 503,
        "gateway_timeout": 504,
    }
    summary = category.get(status)
    for field in ("code", "reason", "type"):
        identifier = details.get(field)
        if isinstance(identifier, str) and identifier in codes:
            summary = f"{identifier}. {summary or category[codes[identifier]]}"
            break
    category = (
        summary or "Unclassified stream error. Check OmniRoute logs for this request."
    )
    for field in ("code", "type"):
        code = details.get(field)
        if code in (
            "AccessDeniedException",
            "ValidationException",
            "ThrottlingException",
            "ModelStreamErrorException",
            "ServiceUnavailableException",
            "InternalServerException",
            "auth_error",
            "invalid_authentication_error",
            "rate_limit_reached_error",
            "engine_overloaded_error",
        ):
            category = f"{code}. {category}"
            break
    message = diagnostic(chunk, body, category)
    return message, status, category

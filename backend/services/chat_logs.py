"""Separate content logs from billing records and the dashboard snapshot."""

import hashlib
import json
import logging
import re
from collections import defaultdict

from backend.storage import db

LIMIT = 65536
SECRET = re.compile(r"(?i)\b(?:bearer\s+|sk-|gsk_|ABSK)[\w./+=-]+")
SENSITIVE = re.compile(
    r"(?i)(password|authorization|api[_-]?key|access[_-]?token|secret|reasoning.*|thinking|signature|redactedContent)"
)


def clean(value):
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items() if not SENSITIVE.fullmatch(k)}
    if isinstance(value, list):
        return [clean(v) for v in value]
    if isinstance(value, str):
        if value.lstrip().startswith(("{", "[")) and re.search(
            r'(?i)"(?:password|api[_-]?key|secret|authorization|access[_-]?token)"\s*:',
            value,
        ):
            try:
                return json.dumps(clean(json.loads(value)), ensure_ascii=False)
            except (ValueError, RecursionError):
                return "[redacted]"
        return SECRET.sub("[redacted]", value)
    return value


def render(value):
    text = json.dumps(clean(value), ensure_ascii=False, indent=2)
    return text if len(text) <= LIMIT else text[:LIMIT] + "\n… [truncated]"


class ChatLog:
    def __init__(self, model, streamed, payload):
        self.model = model
        self.streamed = streamed
        self.payload = payload
        self.key_id = self.provider = self.request_id = self.response = None
        self.parts = defaultdict(list)
        self.remaining = LIMIT
        self.finished = False

    def capture(self, choices):
        for i, choice in enumerate(choices):
            if self.remaining <= 0:
                return
            delta = choice.get("delta") or {}
            index = choice.get("index", i)
            for field in ("content", "refusal"):
                self.append(f"Choice {index} · {field}", delta.get(field))
            for j, call in enumerate(delta.get("tool_calls") or []):
                fn = call.get("function") or {}
                label = f"Choice {index} · tool {call.get('index', j)}"
                self.append(label + " ID", call.get("id"))
                for field in ("name", "arguments"):
                    self.append(label + " " + field, fn.get(field))
            self.append(f"Choice {index} · finish", choice.get("finish_reason"))

    def append(self, label, value):
        if isinstance(value, str) and value and self.remaining > 0:
            self.parts[label].append(value[: self.remaining])
            self.remaining -= len(value)

    def finish(self, error=None):
        if self.finished or self.key_id is None:
            return
        self.finished = True
        try:
            response = self.response
            if self.parts:
                response = {key: "".join(parts) for key, parts in self.parts.items()}
                if self.remaining <= 0:
                    response["truncated"] = True
            with db() as c:
                c.execute(
                    "DELETE FROM console_chat_logs WHERE created_at < now() - interval '7 days'"
                )
                c.execute(
                    """INSERT INTO console_chat_logs
                (key_id,request_id,model,provider,streamed,error,client_messages,provider_response)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (
                        self.key_id,
                        self.request_id,
                        clean(self.model)[:512],
                        self.provider,
                        self.streamed,
                        clean(error),
                        render(self.payload),
                        render(response) if response else None,
                    ),
                )
        except Exception:
            logging.getLogger(__name__).warning(
                "Could not save chat log for request %s", self.request_id
            )


def log_validation_failure(token, body, error):
    """Only retain recognized message fields for a valid developer key."""
    try:
        with db() as c:
            key = c.execute(
                "SELECT id,model FROM access_keys WHERE digest=%s AND active",
                (hashlib.sha256(token.encode()).hexdigest(),),
            ).fetchone()
        if not key:
            return
        body = body if isinstance(body, dict) else {}
        messages = body.get("messages")
        payload = (
            {
                "messages": [
                    {
                        k: m[k]
                        for k in ("role", "content", "tool_calls", "tool_call_id")
                        if k in m
                    }
                    for m in messages
                    if isinstance(m, dict)
                ]
            }
            if isinstance(messages, list)
            else {}
        )
        log = ChatLog(key["model"], body.get("stream") is True, payload)
        log.key_id = key["id"]
        log.finish("HTTP 422 · " + error[:600])
    except Exception:
        logging.getLogger(__name__).warning("Could not log validation failure")

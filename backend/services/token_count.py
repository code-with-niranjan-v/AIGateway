"""Optional Bedrock preflight for requests that would hit a gateway limit."""

import json
import logging
import os
from functools import lru_cache

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from backend.models.choice import Choice

logger = logging.getLogger(__name__)


def converse_input(data):
    messages = []
    system = []
    for m in data.messages:
        texts = (
            [part.text for part in m.content]
            if isinstance(m.content, list)
            else [m.content]
        )
        if m.role in ("system", "developer"):
            text = "\n".join(t for t in texts if t)
            if text.strip():
                system.append({"text": text})
            continue
        blocks = [{"text": t} for t in texts if t]
        for call in m.tool_calls or []:
            blocks.append(
                {
                    "toolUse": {
                        "toolUseId": call.id,
                        "name": call.function.name,
                        "input": json.loads(call.function.arguments or "{}"),
                    }
                }
            )
        if not blocks:
            blocks = [{"text": " "}]
        if m.role == "tool":
            blocks = [
                {
                    "toolResult": {
                        "toolUseId": m.tool_call_id,
                        "status": "success",
                        "content": blocks,
                    }
                }
            ]
        messages.append(
            {
                "role": "assistant" if m.role == "assistant" else "user",
                "content": blocks,
            }
        )
    result = {"messages": messages or [{"role": "user", "content": [{"text": " "}]}]}
    if system:
        result["system"] = system
    if data.tools:
        specs = []
        for tool in data.tools:
            fn = tool.function
            spec = {"name": fn.name, "inputSchema": {"json": fn.parameters or {}}}
            if fn.description is not None:
                spec["description"] = fn.description
            specs.append({"toolSpec": spec})
        config = {"tools": specs}
        if isinstance(data.tool_choice, Choice):
            config["toolChoice"] = {"tool": {"name": data.tool_choice.function.name}}
        elif data.tool_choice in ("required", "auto"):
            config["toolChoice"] = {
                "any" if data.tool_choice == "required" else "auto": {}
            }
        result["toolConfig"] = config
    return {"converse": result}


@lru_cache(maxsize=4)
def client(region):
    return boto3.Session().client(
        "bedrock-runtime",
        region_name=region,
        config=Config(
            connect_timeout=2, read_timeout=5, retries={"total_max_attempts": 1}
        ),
    )


def count_input(data, region):
    try:
        result = client(region).count_tokens(
            modelId=data.model, input=converse_input(data)
        )
        count = result.get("inputTokens")
        if type(count) is int and count > 0:
            return count
    except (BotoCoreError, ClientError, ValueError, TypeError, RecursionError) as exc:
        logger.warning(
            "Bedrock CountTokens unavailable (%s). Using local estimate.",
            type(exc).__name__,
        )
    return None


def count_region(key, entry, data, bound, settings):
    if entry["provider"] != "bedrock" or not settings.bedrock_count_tokens:
        return None
    if data.response_format or any(
        m.reasoning_content or m.reasoning or m.thinking or m.reasoning_details
        for m in data.messages
    ):
        return None
    if (
        bound + data.max_tokens > key["quota"] - key["used"]
        or bound * entry["input_rate"] + data.max_tokens * entry["output_rate"]
        > key["budget"] - key["spent"]
        or (settings.max_input_tokens and bound > settings.max_input_tokens)
    ):
        return os.getenv("BEDROCK_COUNT_REGION")
    return None

"""Run with the gateway running: python test/essay_tool.py "Why trees matter"."""

import argparse
import json
import os
from getpass import getpass
from itertools import count
from pathlib import Path

import httpx

TOOL = {
    "type": "function",
    "function": {
        "name": "save_essay",
        "description": "Save the full essay as a local UTF-8 text file.",
        "strict": True,
        "parameters": {
            "type": "object",
            "properties": {"essay": {"type": "string"}},
            "required": ["essay"],
            "additionalProperties": False,
        },
    },
}


def save_essay(arguments, directory):
    data = json.loads(arguments)
    if not isinstance(data, dict) or set(data) != {"essay"}:
        raise ValueError("Expected only an essay argument")
    text = data["essay"]
    if not isinstance(text, str) or not text.strip():
        raise ValueError("The essay was empty")
    # The client controls the destination and never overwrites a previous run.
    for index in count(1):
        path = directory / ("essay.txt" if index == 1 else f"essay-{index}.txt")
        try:
            with path.open("x", encoding="utf-8") as output:
                output.write(text.strip() + "\n")
            return path
        except FileExistsError:
            continue


def run(client, topic, directory):
    response = client.get("/v1/models")
    response.raise_for_status()
    model = response.json()["data"][0]
    if not model["capabilities"]["tool_calling"]:
        raise ValueError("Enable Allow tool calling under Edit key.")
    messages = [
        {
            "role": "user",
            "content": f"Write a 150-word essay with a title about {topic}. "
            "Call save_essay once with the entire text. After saving, confirm briefly.",
        }
    ]
    body = {
        "model": model["id"],
        "messages": messages,
        "tools": [TOOL],
        "tool_choice": {"type": "function", "function": {"name": "save_essay"}},
        "parallel_tool_calls": False,
    }
    response = client.post("/v1/chat/completions", json=body)
    response.raise_for_status()
    choice = response.json()["choices"][0]
    calls = choice["message"].get("tool_calls") or []
    if choice.get("finish_reason") == "length":
        raise ValueError("Output truncated. Increase the key's default output tokens.")
    if len(calls) != 1 or calls[0]["function"]["name"] != "save_essay":
        raise ValueError("Expected one save_essay tool call.")
    call = calls[0]
    path = save_essay(call["function"]["arguments"], directory)
    print(f"Saved {path}")
    messages.extend(
        [
            {"role": "assistant", "content": None, "tool_calls": calls},
            {
                "role": "tool",
                "tool_call_id": call["id"],
                "content": f"Saved {path.name}",
            },
        ]
    )
    body["tool_choice"] = "none"
    response = client.post("/v1/chat/completions", json=body)
    response.raise_for_status()
    print(response.json()["choices"][0]["message"]["content"])
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Test the gateway with a file-writing tool."
    )
    parser.add_argument("topic", nargs="?", default="the importance of reading")
    args = parser.parse_args()
    key = os.getenv("AI_GATEWAY_API_KEY") or getpass("Gateway developer API key: ")
    try:
        with httpx.Client(
            base_url="http://127.0.0.1:8000",
            trust_env=False,
            timeout=120,
            headers={"Authorization": f"Bearer {key.strip()}"},
        ) as client:
            run(client, args.topic, Path(__file__).resolve().parent)
    except httpx.HTTPStatusError as exc:
        raise SystemExit(
            f"Gateway returned {exc.response.status_code}: {exc.response.text}"
        )
    except (ValueError, OSError, httpx.RequestError) as exc:
        raise SystemExit(str(exc))

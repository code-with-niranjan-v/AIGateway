"""Use the key's configured round limit with one read-only local tool."""

import json
import os
from datetime import datetime, timezone

import httpx

CLOCK = {
    "type": "function",
    "function": {
        "name": "utc_time",
        "description": "Read the current UTC time",
        "parameters": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
}


def run(client, prompt):
    response = client.get("models")
    response.raise_for_status()
    model = response.json()["data"][0]
    options = model["capabilities"]
    limit = options["max_tool_rounds"]
    history = [{"role": "user", "content": prompt}]
    rounds = 0
    while True:
        enabled = options["tool_calling"] and (limit is None or rounds < limit)
        body = {"model": model["id"], "messages": history}
        if enabled:
            body.update(tools=[CLOCK], tool_choice="auto")
        response = client.post("chat/completions", json=body)
        response.raise_for_status()
        message = response.json()["choices"][0]["message"]
        calls = message.get("tool_calls")
        if not calls:
            return message.get("content")
        if not enabled:
            raise RuntimeError("Unexpected tool call on the final answer")
        history.append(
            {
                "role": "assistant",
                "content": message.get("content"),
                "tool_calls": calls,
            }
        )
        for call in calls:
            function = call["function"]
            if (
                function["name"] != "utc_time"
                or json.loads(function["arguments"]) != {}
            ):
                raise ValueError("Unexpected tool or arguments")
            history.append(
                {
                    "role": "tool",
                    "tool_call_id": call["id"],
                    "content": datetime.now(timezone.utc).isoformat(),
                }
            )
        rounds += 1


if __name__ == "__main__":
    with httpx.Client(
        base_url="http://127.0.0.1:8000/v1/",
        headers={"Authorization": "Bearer " + os.environ["AI_GATEWAY_API_KEY"]},
        timeout=None,
        trust_env=False,
    ) as client:
        print(run(client, "Use the clock to tell me the time in UTC."))

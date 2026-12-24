"""Stream a gateway response using the model assigned to your developer key."""

import argparse
import json
import os
from getpass import getpass

import httpx


def display(lines):
    section = None
    seen = set()
    tokens = None
    for line in lines:
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            print()
            if tokens is not None:
                print("Reported reasoning tokens:", tokens)
            if "Thinking" not in seen:
                print("No separate reasoning text arrived in the stream.")
            if "Response" not in seen:
                print("No answer text received.")
            return
        event = json.loads(data)
        if event.get("error") is not None:
            raise SystemExit(event["error"]["message"])
        details = (event.get("usage") or {}).get("completion_tokens_details") or {}
        tokens = details.get("reasoning_tokens", tokens)
        for choice in event.get("choices", []):
            delta = choice.get("delta") or {}
            for label, field in (
                ("Thinking", "reasoning_content"),
                ("Response", "content"),
            ):
                text = delta.get(field)
                if text:
                    if section != label:
                        print(f"\n--- {label} ---")
                        section = label
                        seen.add(label)
                    print(text, end="", flush=True)
            if choice.get("finish_reason") == "length":
                print("\n[Output token limit reached]")
    raise SystemExit("Stream ended before [DONE].")


def main():
    parser = argparse.ArgumentParser(
        description="Stream reasoning and answer text from AI Gateway."
    )
    parser.add_argument(
        "prompt", nargs="?", default="What is 17 times 23? Explain briefly."
    )
    parser.add_argument("--base-url", default="http://127.0.0.1:8000/v1")
    parser.add_argument(
        "--effort", help="Optional reasoning effort supported by your model"
    )
    parser.add_argument(
        "--no-stream",
        action="store_true",
        help="Send one non-streaming request to diagnose provider HTTP errors.",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        help="Requested output limit, subject to the developer key limits",
    )
    args = parser.parse_args()
    key = os.getenv("AI_GATEWAY_API_KEY") or getpass("Gateway developer API key: ")
    with httpx.Client(
        base_url=args.base_url.rstrip("/") + "/",
        timeout=120,
        headers={"Authorization": "Bearer " + key.strip()},
    ) as client:
        models = client.get("models")
        models.raise_for_status()
        info = models.json()["data"][0]
        model = info["id"]
        print("Provider:", info.get("owned_by", "unknown"))
        print("Model:", model)
        body = {
            "model": model,
            "messages": [{"role": "user", "content": args.prompt}],
            "stream": not args.no_stream,
        }
        if not args.no_stream:
            body["stream_options"] = {"include_usage": True}
        if args.max_tokens is not None:
            body["max_tokens"] = args.max_tokens
        if args.effort:
            body["reasoning_effort"] = args.effort
        with client.stream("POST", "chat/completions", json=body) as response:
            if response.is_error:
                response.read()
                if "application/json" in response.headers.get("content-type", ""):
                    raise SystemExit(response.json()["error"]["message"])
            response.raise_for_status()
            if args.no_stream:
                response.read()
                message = response.json()["choices"][0]["message"]
                if message.get("reasoning_content"):
                    print("--- Thinking ---", message["reasoning_content"], sep="\n")
                print("--- Response ---", message.get("content") or "", sep="\n")
            else:
                display(response.iter_lines())


if __name__ == "__main__":
    try:
        main()
    except (httpx.HTTPError, ValueError) as exc:
        raise SystemExit(f"Gateway request failed: {exc}") from None

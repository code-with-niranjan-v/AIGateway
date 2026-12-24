"""One billable direct Bedrock request using local AWS credentials. No gateway key."""

import argparse
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from dotenv import load_dotenv


def inspect_stream(events, on_text=None):
    answer = reasoning = redacted = False
    stop = None
    for event in events:
        if any(key.endswith("Exception") for key in event):
            raise SystemExit("Bedrock reported a stream exception.")
        delta = event.get("contentBlockDelta", {}).get("delta", {})
        text = delta.get("text")
        answer |= bool(text)
        if text and on_text is not None:
            on_text("Response", text)
        block = delta.get("reasoningContent", {})
        reasoning_text = block.get("reasoningText", {}).get("text")
        reasoning_text = reasoning_text or block.get("text")
        reasoning |= bool(reasoning_text)
        if reasoning_text and on_text is not None:
            on_text("Thinking", reasoning_text)
        redacted |= bool(block.get("redactedContent"))
        if "messageStop" in event:
            stop = event["messageStop"].get("stopReason")
    if not stop:
        raise SystemExit("Incomplete Bedrock stream. No messageStop event.")
    return {
        "answer_text": answer,
        "reasoning_text": reasoning,
        "redacted_content": redacted,
        "stop_reason": stop,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "prompt",
        nargs="?",
        default="What is 17 times 23? Explain briefly.",
        help="Prompt to send to Bedrock",
    )
    parser.add_argument(
        "--region", required=True, help="Use the same region as OmniRoute"
    )
    parser.add_argument("--max-tokens", type=int, default=8192)
    args = parser.parse_args()
    load_dotenv(Path(__file__).resolve().parent / ".env", override=False)
    client = boto3.client(
        "bedrock-runtime",
        region_name=args.region,
        config=Config(retries={"total_max_attempts": 1}),
    )
    result = client.converse_stream(
        modelId="moonshotai.kimi-k2.5",
        messages=[
            {
                "role": "user",
                "content": [{"text": args.prompt}],
            }
        ],
        inferenceConfig={"maxTokens": args.max_tokens},
        additionalModelRequestFields={"reasoning_config": "high"},
    )
    section = None

    def display_text(label, text):
        nonlocal section
        if label != section:
            if section is not None:
                print()
            print(f"\n--- {label} ---")
            section = label
        print(text, end="", flush=True)

    summary = inspect_stream(result["stream"], display_text)
    if section is not None:
        print()
    print(summary)


if __name__ == "__main__":
    try:
        main()
    except ClientError as exc:
        error = exc.response["Error"]
        raise SystemExit(f'{error["Code"]}: {error["Message"]}') from None
    except BotoCoreError as exc:
        raise SystemExit(type(exc).__name__) from None

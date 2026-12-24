"""One billable direct Bedrock request using local AWS credentials. No gateway key."""

import argparse
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from dotenv import load_dotenv


def inspect_stream(events):
    answer = reasoning = redacted = False
    stop = None
    for event in events:
        if any(key.endswith("Exception") for key in event):
            raise SystemExit("Bedrock reported a stream exception.")
        delta = event.get("contentBlockDelta", {}).get("delta", {})
        answer |= bool(delta.get("text"))
        block = delta.get("reasoningContent", {})
        reasoning |= bool(block.get("text"))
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
    parser.add_argument("--max-tokens", type=int, default=512)
    args = parser.parse_args()
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
    client = boto3.client(
        "bedrock-runtime",
        region_name=args.region,
        config=Config(retries={"total_max_attempts": 1}),
    )
    result = client.converse_stream(
        modelId="moonshot.kimi-k2.5",
        messages=[
            {
                "role": "user",
                "content": [{"text": args.prompt}],
            }
        ],
        inferenceConfig={"maxTokens": args.max_tokens},
        additionalModelRequestFields={"thinking": {"type": "enabled"}},
    )
    print(inspect_stream(result["stream"]))


if __name__ == "__main__":
    try:
        main()
    except ClientError as exc:
        raise SystemExit(exc.response["Error"]["Code"]) from None
    except BotoCoreError as exc:
        raise SystemExit(type(exc).__name__) from None

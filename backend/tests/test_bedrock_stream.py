from pathlib import Path
from runpy import run_path
from unittest import TestCase

inspect_stream = run_path(
    str(Path(__file__).parents[2] / "test/check_bedrock_stream.py")
)["inspect_stream"]


class BedrockStreamTest(TestCase):
    def test_fields(self):
        for field in ("text", "redactedContent", "signature"):
            events = [
                {
                    "contentBlockDelta": {
                        "delta": {"reasoningContent": {field: "private"}}
                    }
                },
                {"contentBlockDelta": {"delta": {"text": "answer"}}},
                {"messageStop": {"stopReason": "end_turn"}},
            ]
            result = inspect_stream(events)
            self.assertTrue(result["answer_text"])
            self.assertEqual(result["reasoning_text"], field == "text")
            self.assertEqual(result["redacted_content"], field == "redactedContent")
            self.assertNotIn("private", str(result))

    def test_incomplete(self):
        with self.assertRaises(SystemExit):
            inspect_stream([])

    def test_nested_reasoning_text(self):
        events = [
            {
                "contentBlockDelta": {
                    "delta": {
                        "reasoningContent": {
                            "reasoningText": {
                                "text": "private reasoning",
                                "signature": "private signature",
                            }
                        }
                    }
                }
            },
            {"messageStop": {"stopReason": "end_turn"}},
        ]

        result = inspect_stream(events)

        self.assertTrue(result["reasoning_text"])
        self.assertNotIn("private", str(result))

    def test_emits_thinking_and_response_text(self):
        events = [
            {
                "contentBlockDelta": {
                    "delta": {
                        "reasoningContent": {
                            "reasoningText": {"text": "thinking"}
                        }
                    }
                }
            },
            {"contentBlockDelta": {"delta": {"text": "answer"}}},
            {"messageStop": {"stopReason": "end_turn"}},
        ]
        output = []

        inspect_stream(events, lambda label, text: output.append((label, text)))

        self.assertEqual(output, [("Thinking", "thinking"), ("Response", "answer")])

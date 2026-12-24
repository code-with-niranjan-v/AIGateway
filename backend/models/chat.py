import json
from typing import Literal

from pydantic import AliasChoices, Field, model_validator

from .choice import Choice
from .message import Message
from .stream_options import StreamOptions
from .strict_model import StrictModel
from .thinking import Thinking
from .tool import Tool

ReasoningEffort = Literal["none", "minimal", "low", "medium", "high", "xhigh"]


class Chat(StrictModel):
    model: str
    messages: list[Message] = Field(min_length=1)
    max_tokens: int | None = Field(
        default=None,
        ge=1,
        le=2147483647,
        validation_alias=AliasChoices("max_tokens", "max_completion_tokens"),
    )
    reasoning_effort: ReasoningEffort | None = None
    thinking: Thinking | None = None
    include_reasoning: bool | None = None
    reasoning_format: Literal["parsed", "raw", "hidden"] | None = None
    stream: bool = False
    stream_options: StreamOptions | None = None
    top_p: float | None = Field(default=None, ge=0, le=1)
    frequency_penalty: float | None = Field(default=None, ge=-2, le=2)
    presence_penalty: float | None = Field(default=None, ge=-2, le=2)
    stop: str | list[str] | None = Field(default=None, max_length=4096)
    seed: int | None = None
    user: str | None = Field(default=None, max_length=256)
    n: Literal[1] | None = None
    store: Literal[False] | None = None
    response_format: dict | None = None
    temperature: float | None = Field(default=None, ge=0, le=2)
    tools: list[Tool] | None = Field(default=None, min_length=1)
    tool_choice: Literal["auto", "none", "required"] | Choice | None = None
    parallel_tool_calls: bool | None = None

    @model_validator(mode="before")
    @classmethod
    def legacy_functions(cls, raw):
        if not isinstance(raw, dict):
            return raw
        data = dict(raw)
        functions = data.pop("functions", None)
        choice = data.pop("function_call", None)
        if functions is not None:
            if "tools" in data or not isinstance(functions, list):
                raise ValueError("Provide a functions list or tools, not both")
            data["tools"] = [{"type": "function", "function": fn} for fn in functions]
        if choice is not None:
            if "tool_choice" in data:
                raise ValueError("Duplicate tool selection")
            data["tool_choice"] = (
                {"type": "function", "function": choice}
                if isinstance(choice, dict)
                else choice
            )
        return data

    @model_validator(mode="after")
    def validate_tools(self):
        if self.stream_options and not self.stream:
            raise ValueError("stream_options requires streaming")
        names = {tool.function.name for tool in self.tools or []}
        if len(names) != len(self.tools or []):
            raise ValueError("Duplicate tool names")
        if (
            isinstance(self.tool_choice, Choice)
            and self.tool_choice.function.name not in names
        ):
            raise ValueError("Selected function is not declared")
        if not names and (
            self.tool_choice not in (None, "none")
            or self.parallel_tool_calls is not None
        ):
            raise ValueError("Tool settings require tools")
        pending = set()
        for message in self.messages:
            if message.role == "tool":
                if message.tool_call_id not in pending:
                    raise ValueError("Unexpected tool result")
                pending.remove(message.tool_call_id)
            elif pending:
                raise ValueError("Missing tool result")
            for call in message.tool_calls or []:
                if call.id in pending:
                    raise ValueError("Duplicate tool call ID")
                pending.add(call.id)
        if pending:
            raise ValueError("Missing tool result")
        return self

    def tool_rounds(self) -> int:
        """Count assistant batches since the latest user message in supplied history."""
        rounds = 0
        for message in reversed(self.messages):
            if message.role == "user":
                break
            if message.tool_calls:
                rounds += 1
        return rounds

    def uses_tools(self):
        return bool(
            self.tools or any(m.tool_calls or m.tool_call_id for m in self.messages)
        )

    def input_bound(self):
        base = 16 + sum(
            len((m.content if isinstance(m.content, str) else "").encode())
            + len(m.name or "")
            + 16
            for m in self.messages
        )
        if (
            not self.uses_tools()
            and not self.response_format
            and not any(
                m.reasoning_content or m.reasoning or m.thinking or m.reasoning_details
                for m in self.messages
            )
            and not any(isinstance(m.content, list) for m in self.messages)
        ):
            return base
        # Include schemas, arguments, IDs and all results in the preflight reservation.
        payload = self.model_dump(
            exclude_none=True, exclude={"model", "max_tokens", "stream"}
        )
        return (
            16
            + 16 * len(self.messages)
            + len(json.dumps(payload, ensure_ascii=False).encode())
        )

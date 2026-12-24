"""Per-key inference limits and defaults. Provider constraints still apply."""

from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.models.chat import Chat, ReasoningEffort

Positive = Annotated[int, Field(strict=True, ge=1, le=2147483647)]


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    default_output_tokens: Positive = 512
    max_output_tokens: Positive | None = 4096
    max_input_tokens: Positive | None = None
    max_messages: Positive | None = None
    max_tools: Positive | None = 128
    max_parallel_calls: Positive | None = 128
    max_message_chars: Positive | None = 100000
    max_argument_chars: Positive | None = 100000
    timeout_seconds: Positive | None = 120
    bedrock_count_tokens: bool = True
    reasoning_effort: ReasoningEffort | None = None
    allow_streaming: bool = True
    temperature: float | None = Field(None, ge=0, le=2)
    top_p: float | None = Field(None, ge=0, le=1)
    frequency_penalty: float | None = Field(None, ge=-2, le=2)
    presence_penalty: float | None = Field(None, ge=-2, le=2)
    seed: int | None = Field(None, ge=-2147483648, le=2147483647, strict=True)
    tool_choice: Literal["auto", "none", "required"] | None = None

    @model_validator(mode="after")
    def check_output(self):
        if (
            self.max_output_tokens
            and self.default_output_tokens > self.max_output_tokens
        ):
            raise ValueError("Default output tokens exceed the maximum")
        return self

    def apply(self, request: Chat) -> Chat:
        if request.stream and not self.allow_streaming:
            raise HTTPException(403, "Streaming disabled for this key")
        defaults = {
            field: getattr(self, field)
            for field in (
                "temperature",
                "top_p",
                "frequency_penalty",
                "presence_penalty",
                "seed",
            )
            if getattr(request, field) is None
        }
        if request.thinking is None and request.reasoning_effort is None:
            defaults["reasoning_effort"] = self.reasoning_effort
        if request.max_tokens is None:
            defaults["max_tokens"] = self.default_output_tokens
        if request.tools:
            if request.tool_choice is None:
                defaults["tool_choice"] = self.tool_choice
            if self.max_parallel_calls == 1:
                defaults["parallel_tool_calls"] = False
        data = request.model_copy(update=defaults)
        self.check("max_output_tokens", data.max_tokens)
        self.check("max_messages", len(data.messages))
        self.check("max_tools", len(data.tools or []))
        for message in data.messages:
            content = message.content or ""
            size = (
                len(content)
                if isinstance(content, str)
                else sum(len(part.text) for part in content)
            )
            size += (
                len(message.reasoning_content or "")
                + len(message.reasoning or "")
                + len(message.thinking or "")
            )
            self.check("max_message_chars", size)
            self.check("max_parallel_calls", len(message.tool_calls or []))
            for call in message.tool_calls or []:
                self.check("max_argument_chars", len(call.function.arguments))
        return data

    def check(self, field, value):
        limit = getattr(self, field)
        if limit is not None and value > limit:
            raise HTTPException(400, f"{field} exceeded ({value} > {limit})")

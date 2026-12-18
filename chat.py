"""OpenAI Chat Completions text and function-calling payloads."""

import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

FunctionName = Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")]
CallId = Annotated[str, Field(min_length=1, max_length=256)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FunctionRef(StrictModel):
    name: FunctionName


class Definition(FunctionRef):
    description: str | None = None
    parameters: dict | None = None
    strict: bool | None = None


class Tool(StrictModel):
    type: Literal["function"]
    function: Definition


class Choice(StrictModel):
    type: Literal["function"]
    function: FunctionRef


class Invocation(FunctionRef):
    arguments: str = Field(max_length=100000)


class ToolCall(StrictModel):
    id: CallId
    type: Literal["function"]
    function: Invocation


class Message(StrictModel):
    role: Literal["system", "developer", "user", "assistant", "tool"]
    content: str | None = Field(default=None, max_length=100000)
    tool_calls: list[ToolCall] | None = Field(
        default=None, min_length=1, max_length=128
    )
    tool_call_id: CallId | None = None

    @model_validator(mode="after")
    def validate_role(self):
        if self.tool_calls and self.role != "assistant":
            raise ValueError("Only assistants can request tools")
        if (self.role == "tool") != (self.tool_call_id is not None):
            raise ValueError("Only tool messages require a tool_call_id")
        if self.content is None and not self.tool_calls:
            raise ValueError("Missing message content")
        return self


class Chat(StrictModel):
    model: str
    messages: list[Message] = Field(min_length=1, max_length=100)
    max_tokens: int = Field(default=512, ge=1, le=4096)
    stream: Literal[False] = False
    temperature: float | None = Field(default=None, ge=0, le=2)
    tools: list[Tool] | None = Field(default=None, min_length=1, max_length=128)
    tool_choice: Literal["auto", "none", "required"] | Choice | None = None
    parallel_tool_calls: bool | None = None

    @model_validator(mode="after")
    def validate_tools(self):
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

    def uses_tools(self):
        return bool(
            self.tools or any(m.tool_calls or m.tool_call_id for m in self.messages)
        )

    def input_bound(self):
        base = 16 + sum(len((m.content or "").encode()) + 16 for m in self.messages)
        if not self.uses_tools():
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

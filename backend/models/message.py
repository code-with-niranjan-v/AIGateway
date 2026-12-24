from typing import Literal

from pydantic import Field, model_validator

from .strict_model import StrictModel
from .text_part import TextPart
from .tool_call import ToolCall
from .types import CallId, FunctionName


class Message(StrictModel):
    role: Literal["system", "developer", "user", "assistant", "tool"]
    content: str | list[TextPart] | None = None
    # SDK response-only fields sometimes reappear on the next request.
    reasoning_content: str | None = None
    reasoning: str | None = None
    thinking: str | None = None
    reasoning_details: list[dict] | None = None
    annotations: list | None = Field(default=None, exclude=True)
    audio: None = None
    function_call: None = None
    tool_calls: list[ToolCall] | None = Field(default=None, min_length=1)
    tool_call_id: CallId | None = None
    name: FunctionName | None = None
    refusal: None = None  # Common null field in SDK-generated assistant messages.

    @model_validator(mode="after")
    def validate_role(self):
        # Clients may replay our normalized alias alongside the native field.
        if self.reasoning_content and self.reasoning_content in (
            self.reasoning,
            self.thinking,
        ):
            self.reasoning_content = None
        if self.role != "assistant" and any(
            x is not None
            for x in (
                self.reasoning_content,
                self.reasoning,
                self.thinking,
                self.reasoning_details,
            )
        ):
            raise ValueError("Only assistant messages can include reasoning")
        if self.tool_calls and self.role != "assistant":
            raise ValueError("Only assistants can request tools")
        if (self.role == "tool") != (self.tool_call_id is not None):
            raise ValueError("Only tool messages require a tool_call_id")
        if self.content is None and not self.tool_calls:
            raise ValueError("Missing message content")
        return self

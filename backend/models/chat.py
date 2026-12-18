from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .message import Message


class Chat(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: str
    messages: list[Message] = Field(min_length=1, max_length=100)
    max_tokens: int = Field(default=512, ge=1, le=4096)
    stream: Literal[False] = False
    temperature: float | None = Field(default=None, ge=0, le=2)

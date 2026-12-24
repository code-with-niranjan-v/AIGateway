from pydantic import BaseModel, ConfigDict, Field

from .settings import Settings
from .types import Name


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    settings: Settings = Field(default_factory=Settings)
    allow_tools: bool = True
    max_tool_rounds: int | None = Field(default=None, ge=1, le=2147483647, strict=True)
    model: str
    cents: int = Field(gt=0, le=100000000)
    quota: int = Field(gt=0, le=10**12)

    name: Name | None = None
    dynamic_mode: bool = True
    min_output_tokens: int = Field(default=1, ge=1, le=2147483647, strict=True)

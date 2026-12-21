from typing import Literal

from pydantic import Field

from .invocation import Invocation
from .strict_model import StrictModel
from .types import CallId


class ToolCall(StrictModel):
    index: int | None = Field(default=None, exclude=True)
    id: CallId
    type: Literal["function"]
    function: Invocation

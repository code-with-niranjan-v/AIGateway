from typing import Literal

from pydantic import Field, model_validator

from .strict_model import StrictModel


class Thinking(StrictModel):
    type: Literal["enabled", "disabled", "adaptive"]
    budget_tokens: int | None = Field(None, gt=0, strict=True)
    display: Literal["summarized", "omitted"] | None = None

    @model_validator(mode="after")
    def check_budget(self):
        if self.type != "enabled" and self.budget_tokens is not None:
            raise ValueError("A thinking budget requires enabled thinking")
        return self

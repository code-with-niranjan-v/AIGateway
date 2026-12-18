from pydantic import BaseModel, ConfigDict, Field

from .team import Name


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Name = "Default"
    model: str
    cents: int = Field(gt=0, le=100000000)
    quota: int = Field(gt=0, le=10**12)

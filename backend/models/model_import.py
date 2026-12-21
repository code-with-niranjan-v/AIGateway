from typing import Annotated

from pydantic import BaseModel, Field

Provider = Annotated[str, Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,199}$")]
Rate = Annotated[int, Field(strict=True, gt=0, le=100000000)]


class ModelImport(BaseModel):
    model: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:/-]{0,255}$")
    input_rate: Rate
    output_rate: Rate

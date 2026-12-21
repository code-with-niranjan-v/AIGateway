from pydantic import BaseModel, Field


class Preferences(BaseModel):
    cents: int = Field(gt=0, le=100000000)
    quota: int = Field(gt=0, le=10**12)
    threshold: int = Field(ge=1, le=100)

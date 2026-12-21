from pydantic import BaseModel

from .types import Name


class Team(BaseModel):
    name: Name

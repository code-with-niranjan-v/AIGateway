from typing import Literal

from .definition import Definition
from .strict_model import StrictModel


class Tool(StrictModel):
    type: Literal["function"]
    function: Definition

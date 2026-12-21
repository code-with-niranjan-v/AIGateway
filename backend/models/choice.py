from typing import Literal

from .function_ref import FunctionRef
from .strict_model import StrictModel


class Choice(StrictModel):
    type: Literal["function"]
    function: FunctionRef

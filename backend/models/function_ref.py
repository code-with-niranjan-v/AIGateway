from .strict_model import StrictModel
from .types import FunctionName


class FunctionRef(StrictModel):
    name: FunctionName

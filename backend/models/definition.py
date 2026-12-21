from .function_ref import FunctionRef


class Definition(FunctionRef):
    description: str | None = None
    parameters: dict | None = None
    strict: bool | None = None

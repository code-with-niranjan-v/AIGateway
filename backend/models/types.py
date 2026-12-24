from typing import Annotated

from pydantic import Field, StringConstraints

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
]


FunctionName = str
CallId = Annotated[str, Field(min_length=1, max_length=256)]

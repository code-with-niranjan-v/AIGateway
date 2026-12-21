from typing import Literal

from .strict_model import StrictModel


class TextPart(StrictModel):
    type: Literal["text"]
    text: str

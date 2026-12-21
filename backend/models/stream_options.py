from .strict_model import StrictModel


class StreamOptions(StrictModel):
    include_usage: bool = False

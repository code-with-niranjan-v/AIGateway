from .policy import Policy


class KeyUpdate(Policy):
    version: int
    paused: bool

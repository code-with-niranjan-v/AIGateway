"""Request-local aliases for tool names outside the common provider alphabet."""

import hashlib
import re

from backend.models.choice import Choice

SAFE = re.compile(r"[A-Za-z0-9_-]{1,64}")


def references(data):
    for tool in data.tools or []:
        yield tool.function
    if isinstance(data.tool_choice, Choice):
        yield data.tool_choice.function
    for message in data.messages:
        if message.role == "tool" and message.name is not None:
            yield message
        for call in message.tool_calls or []:
            yield call.function


def map_tools(data):
    names = {ref.name for ref in references(data)}
    unsafe = sorted(name for name in names if not SAFE.fullmatch(name))
    if not unsafe:
        return data, {}
    aliases = {}
    reverse = {}
    for name in unsafe:
        stem = re.sub(r"[^A-Za-z0-9_-]+", "_", name)[:36]
        digest = hashlib.sha256(name.encode()).hexdigest()[:16]
        base = f"fn_{stem}_{digest}"
        alias = base
        counter = 0
        while alias in names or alias in reverse:
            counter += 1
            alias = f"{base}_{counter}"
        aliases[name] = alias
        reverse[alias] = name
    mapped = data.model_copy(deep=True)
    for ref in references(mapped):
        ref.name = aliases.get(ref.name, ref.name)
    return mapped, reverse


def restore_names(message, reverse):
    if not reverse or not message:
        return
    functions = [call.get("function") for call in message.get("tool_calls") or []]
    functions.append(message.get("function_call"))
    for fn in functions:
        if fn and fn.get("name") in reverse:
            fn["name"] = reverse[fn["name"]]


class StreamNames:
    """Hold only potential alias fragments, independently per choice and call."""

    def __init__(self, reverse):
        self.reverse = reverse
        self.prefixes = {name[:i] for name in reverse for i in range(1, len(name))}
        self.pending = {}

    def restore(self, choices):
        if not self.reverse:
            return
        for i, choice in enumerate(choices):
            index = choice.get("index", i)
            delta = choice.get("delta") or {}
            calls = delta.get("tool_calls") or []
            for j, call in enumerate(calls):
                fn = call.get("function") or {}
                key = (index, call.get("index", j))
                part = fn.get("name")
                if not part and not (key in self.pending and fn.get("arguments")):
                    continue
                name = self.pending.pop(key, "") + (part or "")
                if (
                    name in self.prefixes
                    and not fn.get("arguments")
                    and not choice.get("finish_reason")
                ):
                    self.pending[key] = name
                    fn.pop("name", None)
                else:
                    fn["name"] = self.reverse.get(name, name)
            if delta.get("function_call"):
                restore_names({"function_call": delta["function_call"]}, self.reverse)
            if choice.get("finish_reason"):
                extra = self.flush(index)
                if extra:
                    choice["delta"] = delta
                    delta.setdefault("tool_calls", []).extend(extra)

    def flush(self, index):
        return [
            {"index": key[1], "function": {"name": self.pending.pop(key)}}
            for key in list(self.pending)
            if key[0] == index
        ]

"""Keep provider-returned reasoning separate from the assistant's answer."""


def expose_reasoning(choice, field):
    message = choice.get(field)
    if not isinstance(message, dict) or message.get("reasoning_content") is not None:
        return
    for key in ("reasoning", "thinking"):
        value = message.get(key)
        if isinstance(value, str) and value:
            message["reasoning_content"] = value
            return

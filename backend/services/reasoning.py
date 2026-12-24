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


def provider_settings(data, provider):
    """Moonshot K2.5 uses a thinking switch and fixed sampling parameters."""
    from backend.models.thinking import Thinking

    if provider != "moonshot" or data.model.lower() != "kimi-k2.5":
        return data
    if data.thinking is not None:
        enabled = data.thinking.type != "disabled"
    else:
        enabled = (
            data.reasoning_effort != "none"
            and data.include_reasoning is not False
            and data.reasoning_format != "hidden"
        )
    return data.model_copy(
        update={
            "thinking": Thinking(type="enabled" if enabled else "disabled"),
            "reasoning_effort": None,
            "include_reasoning": None,
            "reasoning_format": None,
            "temperature": None,
            "top_p": None,
            "frequency_penalty": None,
            "presence_penalty": None,
        }
    )

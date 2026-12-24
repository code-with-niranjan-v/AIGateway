"""Keep provider-returned reasoning separate from the assistant's answer."""


def expose_reasoning(choice, field):
    message = choice.get(field)
    if not isinstance(message, dict) or message.get("reasoning_content"):
        return
    for key in ("reasoning", "thinking"):
        value = message.get(key)
        if isinstance(value, str) and value:
            message["reasoning_content"] = value
            return


def bedrock_kimi_ai(data, provider):
    return provider == "bedrock" and data.model.lower() == "moonshotai.kimi-k2.5"


def bedrock_kimi(data, provider):
    return provider == "bedrock" and data.model.lower() == "moonshot.kimi-k2.5"


def provider_body(data, provider):
    body = data.model_dump(exclude_none=True)
    # OmniRoute only auto-translates thinking for Claude on Converse.
    if bedrock_kimi_ai(data, provider):
        effort = body.pop("reasoning_effort", None)
        thinking = body.pop("thinking", {})
        if thinking.get("type") == "enabled":
            body["additionalModelRequestFields"] = {
                "reasoning_config": {
                    "minimal": "low",
                    "low": "low",
                    "medium": "medium",
                }.get(effort, "high")
            }
    elif bedrock_kimi(data, provider) and "thinking" in body:
        body["additionalModelRequestFields"] = {"thinking": body.pop("thinking")}
    return body


def provider_settings(data, provider):
    """Moonshot K2.5 uses a thinking switch and fixed sampling parameters."""
    from backend.models.thinking import Thinking

    if (
        not bedrock_kimi_ai(data, provider)
        and not bedrock_kimi(data, provider)
        and (provider != "moonshot" or data.model.lower() != "kimi-k2.5")
    ):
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
            "reasoning_effort": data.reasoning_effort
            if bedrock_kimi_ai(data, provider)
            else None,
            "include_reasoning": None,
            "reasoning_format": None,
            "temperature": None,
            "top_p": None,
            "frequency_penalty": None,
            "presence_penalty": None,
        }
    )

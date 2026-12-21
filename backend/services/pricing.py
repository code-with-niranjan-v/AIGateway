from fastapi import HTTPException

# Nano-USD per token, standard text pricing. Verify against the provider before use.
prices = {"gpt-4o-mini": (150, 600), "gpt-4.1-mini": (400, 1600)}

prices.update(
    {
        "anthropic.claude-sonnet-4-6": (3000, 15000),
        "anthropic.claude-haiku-4-5": (1000, 5000),
    }
)


def provider(model):
    return "bedrock" if model.startswith("anthropic.") else "openai"


def check_provider(c, model):
    if (
        provider(model) == "bedrock"
        and not c.execute("SELECT bedrock FROM preferences FOR SHARE").fetchone()[
            "bedrock"
        ]
    ):
        raise HTTPException(403, "Enable Amazon Bedrock in provider settings first")

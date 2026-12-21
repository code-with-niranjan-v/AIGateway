from fastapi import HTTPException


def check_provider(c, model):
    row = c.execute(
        "SELECT provider,input_rate,output_rate FROM gateway_models WHERE model=%s",
        (model,),
    ).fetchone()
    if not row:
        raise HTTPException(400, "Unknown model")
    if (
        row["provider"] == "bedrock"
        and not c.execute("SELECT bedrock FROM preferences FOR SHARE").fetchone()[
            "bedrock"
        ]
    ):
        raise HTTPException(403, "Enable Amazon Bedrock in provider settings first")
    return row

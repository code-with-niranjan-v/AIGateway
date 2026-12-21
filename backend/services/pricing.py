from backend.services.providers import require_enabled
from fastapi import HTTPException


def check_provider(c, model):
    row = c.execute(
        "SELECT provider,input_rate,output_rate FROM gateway_models WHERE model=%s",
        (model,),
    ).fetchone()
    if not row:
        raise HTTPException(400, "Unknown model")
    require_enabled(c, row["provider"])
    return row

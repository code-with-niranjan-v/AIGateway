import os
from pathlib import Path

from fastapi import HTTPException

router = "http://127.0.0.1:20128/v1"


def router_key():
    secret = Path(".local/router-key")
    key = os.getenv("OMNIROUTE_API_KEY") or (
        secret.read_text().strip() if secret.exists() else ""
    )
    if not key:
        raise HTTPException(503, "Configure the internal OmniRoute key")
    return key

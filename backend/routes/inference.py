from fastapi import APIRouter, Depends

from backend.models.chat import Chat
from backend.services.auth import bearer
from backend.services.inference import chat
from backend.services.keys import lookup
from backend.storage import db

router = APIRouter()


@router.get("/v1/models")
def models(token=Depends(bearer)):
    with db() as c:
        model = lookup(c, token)["model"]
    return {
        "object": "list",
        "data": [{"id": model, "object": "model", "owned_by": "openai"}],
    }


@router.post("/v1/chat/completions")
def complete(data: Chat, token=Depends(bearer)):
    return chat(data, token)

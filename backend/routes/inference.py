from fastapi import APIRouter, Depends

from backend.models.chat import Chat
from backend.services import inference
from backend.services.auth import bearer

router = APIRouter()


@router.get("/v1/models")
def models(token=Depends(bearer)):
    return inference.models(token)


@router.post("/v1/chat/completions")
def chat(data: Chat, token=Depends(bearer)):
    return inference.chat(data, token)

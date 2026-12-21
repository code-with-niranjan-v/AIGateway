from fastapi import APIRouter
from backend.models.provider import ProviderAccess
from backend.services.providers import configure_bedrock
from backend.services.auth import manage

router = APIRouter()


@router.put("/api/providers/bedrock", dependencies=manage)
def bedrock(data: ProviderAccess):
    return configure_bedrock(data.enabled)

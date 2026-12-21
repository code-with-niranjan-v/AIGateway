from fastapi import APIRouter

from backend.models.provider import ProviderAccess
from backend.services.auth import manage
from backend.services import providers

router = APIRouter(prefix="/api/providers", dependencies=manage)


@router.post("/sync")
def sync():
    return providers.sync()


@router.put("/{provider}")
def configure(provider: str, data: ProviderAccess):
    return providers.configure(provider, data.enabled)

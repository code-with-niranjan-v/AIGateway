from fastapi import APIRouter, Body

from backend.models.model_import import ModelImport, Provider
from backend.services import catalog
from backend.services.auth import manage

router = APIRouter(prefix="/api/providers/{provider}/models", dependencies=manage)


@router.get("")
def discover(provider: Provider):
    return catalog.discover(provider)


@router.post("")
def add(
    provider: Provider, items: list[ModelImport] = Body(min_length=1, max_length=1000)
):
    return catalog.add_models(provider, items)

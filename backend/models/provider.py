from pydantic import BaseModel, StrictBool


class ProviderAccess(BaseModel):
    enabled: StrictBool

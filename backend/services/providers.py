from backend.services.audit import audit
from backend.storage import db


def configure_bedrock(enabled):
    with db() as c:
        c.execute("UPDATE preferences SET bedrock=%s", (enabled,))
        audit(
            c, "Enabled provider" if enabled else "Disabled provider", "Amazon Bedrock"
        )
    return {"updated": True}

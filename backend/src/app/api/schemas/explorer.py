from pydantic import BaseModel, ConfigDict

from app.repositories.models import SkipReason


class SkippedFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str
    reason: SkipReason

from datetime import datetime
from pydantic import BaseModel


class CreditsResponse(BaseModel):
    available_credits: int
    used_credits: int
    total_credits: int
    tier: str
    updated_at: datetime


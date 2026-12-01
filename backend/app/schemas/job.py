from datetime import datetime
from typing import Optional, Any
from pydantic import BaseModel


class CreditsResponse(BaseModel):
    available_credits: int
    used_credits: int
    total_credits: int
    tier: str
    updated_at: datetime


class JobResponse(BaseModel):
    id: str
    job_type: str
    status: str
    progress: int
    error_message: Optional[str] = None
    result_data: Optional[Any] = None
    created_at: datetime
    completed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


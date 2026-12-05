from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class APIStatusResponse(BaseModel):
    status: str = "ok"
    message: Optional[str] = None
    timestamp: Optional[str] = None


class PaginatedResponse(BaseModel):
    total: int = 0
    page: int = 1
    page_size: int = 50
    items: List[Any] = Field(default_factory=list)

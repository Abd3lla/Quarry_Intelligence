from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any

class JobCreate(BaseModel):
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    radius_km: float = Field(..., gt=0)
    max_usd_cost: Optional[float] = None

class JobResponse(BaseModel):
    job_id: str
    status: str
    latitude: float
    longitude: float
    radius_km: float

class HealthResponse(BaseModel):
    status: str
    queue_depth: int
    worker_count: int
    recent_error_rate: float

class SiteListResponse(BaseModel):
    site_id: str
    job_id: str
    status: str
    record_data: Dict[str, Any]
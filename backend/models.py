from sqlalchemy import Column, String, Float, JSON, ForeignKey
from database import Base
import uuid
import datetime

class Job(Base):
    __tablename__ = "jobs"

    id = Column(String, primary_key=True, index=True, default=lambda: str(uuid.uuid4()))
    status = Column(String, default="pending") # pending, running, completed, failed
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    radius_km = Column(Float, nullable=False)
    created_at = Column(String, default=lambda: datetime.datetime.now(datetime.UTC).isoformat())
    error_message = Column(String, nullable=True)
    max_usd_cost = Column(Float, nullable=True)  # None = no budget limit

class Site(Base):
    __tablename__ = "sites"

    site_id = Column(String, primary_key=True, index=True)
    job_id = Column(String, ForeignKey("jobs.id"))
    name = Column(String, index=True, nullable=True)
    status = Column(String, default="Active")
    record_data = Column(JSON, nullable=False)
    created_at = Column(String, default=lambda: datetime.datetime.now(datetime.UTC).isoformat())
import os
import logging
from fastapi import FastAPI, Depends, HTTPException, BackgroundTasks, Query
from sqlalchemy.orm import Session
from typing import List, Optional
import models
import schemas
import services
from database import engine, get_db

# --- NEW: Configure Centralized Logging ---
log_level_str = os.getenv("LOG_LEVEL", "INFO").upper()
log_level = getattr(logging, log_level_str, logging.INFO)

logging.basicConfig(
    level=log_level,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)
logger.info(f"Starting Quarry API. Log level set to {log_level_str}")
# ----------------------------------------

models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="Quarry Extraction API")

@app.post("/api/jobs", response_model=dict[str, str])
def create_job(job_in: schemas.JobCreate, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    logger.info(f"Creating new job for lat:{job_in.latitude}, lon:{job_in.longitude}, radius:{job_in.radius_km}")
    
    db_job = models.Job(
        latitude=job_in.latitude,
        longitude=job_in.longitude,
        radius_km=job_in.radius_km,
        max_usd_cost=job_in.max_usd_cost,
    )
    db.add(db_job)
    db.commit()
    db.refresh(db_job)
    
    background_tasks.add_task(services.process_job_task, db_job.id, db)
    return {"job_id": db_job.id}

@app.get("/api/jobs")
def list_jobs(
    skip: int = Query(0, ge=0),
    limit: int = Query(10, le=100),
    db: Session = Depends(get_db)
):
    total = db.query(models.Job).count()
    jobs = db.query(models.Job).order_by(models.Job.created_at.desc()).offset(skip).limit(limit).all()
    
    return {
        "total": total,
        "jobs": jobs
    }

@app.get("/api/jobs/{job_id}")
def get_job(job_id: str, db: Session = Depends(get_db)):
    job = db.query(models.Job).filter(models.Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    sites = db.query(models.Site).filter(models.Site.job_id == job_id).all()
    
    # Aggregate Metrics
    total_tokens_in = sum(s.record_data.get("metrics", {}).get("llm_tokens_in", 0) for s in sites)
    total_tokens_out = sum(s.record_data.get("metrics", {}).get("llm_tokens_out", 0) for s in sites)
    total_cost = sum(s.record_data.get("metrics", {}).get("usd_cost", 0.0) for s in sites)
    total_latency = sum(s.record_data.get("metrics", {}).get("latency_ms", 0) for s in sites)
    
    return {
        "id": job.id,
        "status": job.status,
        "latitude": job.latitude,
        "longitude": job.longitude,
        "radius_km": job.radius_km,
        "max_usd_cost": job.max_usd_cost,
        "created_at": job.created_at,
        "error_message": job.error_message,
        "result_count": len(sites),
        "metrics": {
            "total_tokens_in": total_tokens_in,
            "total_tokens_out": total_tokens_out,
            "total_usd_cost": total_cost,
            "total_latency_ms": total_latency
        }
    }

@app.get("/api/sites", response_model=list[dict])
def list_sites(
    q: Optional[str] = None,
    status: Optional[str] = None,
    job_id: Optional[str] = None, 
    skip: int = Query(0, ge=0),
    limit: int = Query(50, le=100), # Limits payload to max 100 items per request
    db: Session = Depends(get_db)
):
    query = db.query(models.Site)
    
    if job_id:
        query = query.filter(models.Site.job_id == job_id)
    if status:
        query = query.filter(models.Site.status == status)
    if q:
        # Performs a case-insensitive sub-string match (e.g. "car" matches "Carrieres de Chauvigny")
        query = query.filter(models.Site.name.ilike(f"%{q}%"))
    
    sites = query.offset(skip).limit(limit).all()
    return [site.record_data for site in sites]

@app.get("/api/sites/{site_id}")
def get_site(site_id: str, db: Session = Depends(get_db)):
    site = db.query(models.Site).filter(models.Site.site_id == site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")
    return site.record_data

@app.get("/api/health", response_model=schemas.HealthResponse)
def health_check(db: Session = Depends(get_db)):
    pending_jobs = db.query(models.Job).filter(models.Job.status == "pending").count()
    failed_jobs = db.query(models.Job).filter(models.Job.status == "failed").count()
    total_jobs = db.query(models.Job).count()
    
    error_rate = (failed_jobs / total_jobs) if total_jobs > 0 else 0.0

    return schemas.HealthResponse(
        status="healthy",
        queue_depth=pending_jobs,
        worker_count=1,
        recent_error_rate=error_rate
    )
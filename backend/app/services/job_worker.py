import asyncio
import logging
import traceback
from datetime import datetime
from typing import Callable, Any, Dict
from sqlalchemy.orm import Session
from backend.app.database import SessionLocal
from backend.app.models.job import GenerationJob

logger = logging.getLogger(__name__)


class JobWorker:
    @staticmethod
    def create_job(db: Session, user_id: str, job_type: str) -> GenerationJob:
        job = GenerationJob(
            user_id=user_id,
            job_type=job_type,
            status="queued",
            progress=0
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        return job

    @staticmethod
    def update_progress(job_id: str, progress: int, status: str = "processing", stage: str = None,
                        eta_seconds: float = None):
        db = SessionLocal()
        try:
            job = db.query(GenerationJob).filter(GenerationJob.id == job_id).first()
            if job:
                job.progress = progress
                job.status = status
                if stage:
                    # human-readable step + estimated seconds remaining, shown in the UI
                    job.result_data = {"stage": stage, "eta_seconds": round(eta_seconds) if eta_seconds else None,
                                       "stage_started_at": datetime.utcnow().isoformat() + "Z"}
                db.commit()
        finally:
            db.close()

    @staticmethod
    def complete_job(job_id: str, result_data: Dict[str, Any]):
        db = SessionLocal()
        try:
            job = db.query(GenerationJob).filter(GenerationJob.id == job_id).first()
            if job:
                job.status = "completed"
                job.progress = 100
                job.completed_at = datetime.utcnow()
                job.result_data = result_data
                db.commit()
        finally:
            db.close()

    @staticmethod
    def fail_job(job_id: str, error_message: str):
        db = SessionLocal()
        try:
            job = db.query(GenerationJob).filter(GenerationJob.id == job_id).first()
            if job:
                job.status = "failed"
                job.error_message = error_message
                job.completed_at = datetime.utcnow()
                db.commit()
        finally:
            db.close()

    @staticmethod
    def run_async_task(job_id: str, task_coro_func: Callable[[str], Any]):
        """
        Schedules task on the running asyncio loop with robust error handling.
        """
        async def _wrapper():
            JobWorker.update_progress(job_id, 10, "processing")
            try:
                result = await task_coro_func(job_id)
                JobWorker.complete_job(job_id, result or {})
            except Exception as e:
                err_msg = f"{str(e)}\n{traceback.format_exc()}"
                logger.error(f"Job {job_id} failed: {err_msg}")
                JobWorker.fail_job(job_id, str(e))

        asyncio.create_task(_wrapper())


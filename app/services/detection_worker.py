import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import uuid

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from app.core.detection_config import (
    DETECTION_JOB_LEASE_TIMEOUT_SECONDS,
    DETECTION_JOB_RETRY_BASE_SECONDS,
    DETECTION_JOB_RETRY_MAX_SECONDS,
)
from app.core.detection_engine import evaluate_event
from app.models.detection_job import DetectionJob
from app.models.event import Event

logger = logging.getLogger(__name__)
MAX_ERROR_LENGTH = 2000


@dataclass(frozen=True)
class DetectionJobClaim:
    id: int
    event_id: int
    attempts: int
    max_attempts: int
    locked_by: str


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _require_session_without_transaction(db: Session) -> None:
    if db.in_transaction():
        raise RuntimeError(
            "Detection worker operations require a session without an active transaction."
        )


def _claim_token(worker_id: str | None) -> str:
    suffix = str(uuid.uuid4())
    prefix = f"{worker_id}:" if worker_id else ""
    return f"{prefix[: 99 - len(suffix)]}{suffix}"


def claim_next_detection_job(
    db: Session,
    worker_id: str | None = None,
) -> DetectionJobClaim | None:
    _require_session_without_transaction(db)
    now = utc_now()
    stale_before = now - timedelta(seconds=DETECTION_JOB_LEASE_TIMEOUT_SECONDS)
    claim = None

    with db.begin():
        exhausted_stale_jobs = (
            db.query(DetectionJob)
            .filter(
                DetectionJob.status == "processing",
                DetectionJob.locked_at <= stale_before,
                DetectionJob.attempts >= DetectionJob.max_attempts,
            )
            .with_for_update(skip_locked=True)
            .all()
        )
        for stale_job in exhausted_stale_jobs:
            stale_job.status = "failed"
            stale_job.locked_at = None
            stale_job.locked_by = None
            stale_job.last_error = (
                "Processing lease expired after maximum attempts."
            )

        job = (
            db.query(DetectionJob)
            .filter(
                or_(
                    and_(
                        DetectionJob.status == "pending",
                        DetectionJob.available_at <= now,
                    ),
                    and_(
                        DetectionJob.status == "processing",
                        DetectionJob.locked_at <= stale_before,
                        DetectionJob.attempts < DetectionJob.max_attempts,
                    ),
                )
            )
            .order_by(
                func.coalesce(DetectionJob.available_at, DetectionJob.locked_at),
                DetectionJob.id,
            )
            .with_for_update(skip_locked=True)
            .first()
        )
        if job is not None:
            token = _claim_token(worker_id)
            job.status = "processing"
            job.attempts += 1
            job.locked_at = now
            job.locked_by = token
            job.last_error = None
            db.flush()
            claim = DetectionJobClaim(
                id=job.id,
                event_id=job.event_id,
                attempts=job.attempts,
                max_attempts=job.max_attempts,
                locked_by=token,
            )

    return claim


def _error_detail(error: Exception) -> str:
    detail = f"{type(error).__name__}: {error}"
    return detail[:MAX_ERROR_LENGTH]


def _retry_delay(attempts: int) -> int:
    exponent = min(max(attempts - 1, 0), 30)
    return min(
        DETECTION_JOB_RETRY_BASE_SECONDS * (2**exponent),
        DETECTION_JOB_RETRY_MAX_SECONDS,
    )


def _job_claim(job: DetectionJob | DetectionJobClaim) -> DetectionJobClaim:
    if isinstance(job, DetectionJobClaim):
        return job
    if job.locked_by is None:
        raise ValueError("Detection job must have an active worker lease.")
    return DetectionJobClaim(
        id=job.id,
        event_id=job.event_id,
        attempts=job.attempts,
        max_attempts=job.max_attempts,
        locked_by=job.locked_by,
    )


def process_detection_job(job: DetectionJob | DetectionJobClaim, db: Session) -> bool:
    _require_session_without_transaction(db)
    claim = _job_claim(job)
    try:
        with db.begin():
            current_job = (
                db.query(DetectionJob)
                .filter(
                    DetectionJob.id == claim.id,
                    DetectionJob.status == "processing",
                    DetectionJob.locked_by == claim.locked_by,
                )
                .with_for_update()
                .first()
            )
            if current_job is None:
                return False

            event = db.query(Event).filter(Event.id == current_job.event_id).first()
            if event is None:
                raise LookupError(f"Detection job {claim.id} event was not found.")

            evaluate_event(event, db)
            current_job.status = "completed"
            current_job.locked_at = None
            current_job.locked_by = None
            current_job.last_error = None
    except Exception as error:
        detail = _error_detail(error)
        logger.exception("Detection job %s failed", claim.id)
        try:
            with db.begin():
                current_job = (
                    db.query(DetectionJob)
                    .filter(
                        DetectionJob.id == claim.id,
                        DetectionJob.status == "processing",
                        DetectionJob.locked_by == claim.locked_by,
                    )
                    .with_for_update()
                    .first()
                )
                if current_job is None:
                    return False

                current_job.last_error = detail
                current_job.locked_at = None
                current_job.locked_by = None
                if current_job.attempts >= current_job.max_attempts:
                    current_job.status = "failed"
                else:
                    current_job.status = "pending"
                    current_job.available_at = utc_now() + timedelta(
                        seconds=_retry_delay(current_job.attempts)
                    )
        except Exception:
            logger.exception("Unable to persist retry state for detection job %s", claim.id)
            raise
        return False

    return True


def process_pending_detection_jobs(
    db: Session,
    worker_id: str | None = None,
    limit: int = 100,
) -> int:
    processed = 0
    for _ in range(limit):
        claim = claim_next_detection_job(db, worker_id)
        if claim is None:
            break
        if process_detection_job(claim, db):
            processed += 1
    return processed

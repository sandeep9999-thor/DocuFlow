
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.processing_job import ProcessingJob

def claim_next_job(
    db: Session,
    lease_seconds: int = 300,
) -> ProcessingJob | None:
    """
    Atomically claim the next available processing job.

    A job is eligible when:
    - It is queued, or its previous worker lease expired.
    - Its scheduled availability time has arrived.
    - It has attempts remaining.
    - Its document is not being deleted.
    """

    if lease_seconds <= 0:
        raise ValueError("Lease duration must be positive.")

    now = datetime.now(timezone.utc)

    statement = (
        select(ProcessingJob, Document)
        .join(
            Document,
            ProcessingJob.document_id == Document.id,
        )
        .where(
            ProcessingJob.status.in_(["queued", "processing"]),
            ProcessingJob.attempts < ProcessingJob.max_attempts,
            ProcessingJob.available_at <= now,
            or_(
                ProcessingJob.locked_until.is_(None),
                ProcessingJob.locked_until <= now,
            ),
            Document.status.in_(["uploaded", "processing"]),
        )
        .order_by(
            ProcessingJob.available_at.asc(),
            ProcessingJob.created_at.asc(),
        )
        .limit(1)
        .with_for_update(skip_locked=True)
    )

    try:
        result = db.execute(statement).first()

        if result is None:
            return None

        job, document = result

        job.status = "processing"
        job.attempts += 1
        job.locked_until = now + timedelta(seconds=lease_seconds)

        document.status = "processing"

        db.commit()
        db.refresh(job)

        return job

    except Exception:
        db.rollback()
        raise


def recover_expired_jobs(db: Session) -> int:
    """
    Recover jobs whose worker lease has expired.

    Returns the number of recovered jobs.
    """

    now = datetime.now(timezone.utc)

    try:
        expired_jobs = db.execute(
            select(ProcessingJob)
            .where(
                ProcessingJob.status == "processing",
                ProcessingJob.locked_until <= now,
            )
            .with_for_update(skip_locked=True)
        ).scalars().all()

        for job in expired_jobs:
            if job.attempts >= job.max_attempts:
                job.status = "failed"

                db.execute(
                    update(Document)
                    .where(Document.id == job.document_id)
                    .values(status="failed")
                )
            else:
                job.status = "queued"

            job.locked_until = None

        db.commit()
        return len(expired_jobs)

    except Exception:
        db.rollback()
        raise


def complete_job(
    db: Session,
    job_id,
    expected_locked_until: datetime,
    extracted_text: str,
) -> None:
    """
    Atomically save extracted text and complete its processing job.

    The expected lease expiry prevents a stale worker from
    completing a job that has already been reclaimed.
    """

    if not extracted_text or not extracted_text.strip():
        raise ValueError("Extracted text cannot be empty.")

    try:
        job = db.execute(
            select(ProcessingJob)
            .where(
                ProcessingJob.id == job_id,
                ProcessingJob.status == "processing",
            )
            .with_for_update()
        ).scalar_one_or_none()

        if job is None or job.locked_until != expected_locked_until:
            raise RuntimeError(
                "Job lease is no longer valid. Cannot complete this job."
            )

        document = db.execute(
            select(Document)
            .where(Document.id == job.document_id)
            .with_for_update()
        ).scalar_one_or_none()

        if document is None or document.status != "processing":
            raise RuntimeError(
                "Document is no longer available for processing."
            )

        document.extracted_text = extracted_text
        document.extracted_at = datetime.now(timezone.utc)
        document.status = "ready"

        job.status = "completed"
        job.locked_until = None
        job.last_error = None

        db.commit()

    except Exception:
        db.rollback()
        raise

def fail_job(
    db: Session,
    job_id,
    expected_locked_until: datetime,
    error_message: str,
) -> None:
    """
    Record a processing failure and either schedule a retry
    or permanently fail the job.
    """

    if not error_message or not error_message.strip():
        raise ValueError("Error message cannot be empty.")

    try:
        job = db.execute(
            select(ProcessingJob)
            .where(
                ProcessingJob.id == job_id,
                ProcessingJob.status == "processing",
            )
            .with_for_update()
        ).scalar_one_or_none()

        if job is None or job.locked_until != expected_locked_until:
            raise RuntimeError(
                "Job lease is no longer valid. Cannot record failure."
            )

        document = db.execute(
            select(Document)
            .where(Document.id == job.document_id)
            .with_for_update()
        ).scalar_one_or_none()

        if document is None or document.status != "processing":
            raise RuntimeError(
                "Document is no longer available for processing."
            )

        job.last_error = error_message.strip()[:1000]
        job.locked_until = None

        if job.attempts >= job.max_attempts:
            job.status = "failed"
            document.status = "failed"
        else:
            retry_delay = 60 * (2 ** (job.attempts - 1))
            job.status = "queued"
            job.available_at = (
                datetime.now(timezone.utc)
                + timedelta(seconds=retry_delay)
            )

        db.commit()

    except Exception:
        db.rollback()
        raise
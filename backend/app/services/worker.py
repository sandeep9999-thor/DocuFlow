
import logging

from sqlalchemy.orm import Session

from app.models.document import Document
from app.repositories.processing_job import (
    claim_next_job,
    complete_job,
    fail_job,
    recover_expired_jobs as recover_expired_jobs_repository,
)
from app.services.pdf_extractor import extract_text


logger = logging.getLogger(__name__)


def process_next_job(db: Session) -> bool:
    """
    Claim and process one available PDF job.

    Returns True if a job was claimed.
    Returns False if no job was available.
    """

    job = claim_next_job(db)

    if job is None:
        return False

    job_id = job.id
    lease = job.locked_until

    try:
        document = db.get(Document, job.document_id)

        if document is None:
            raise FileNotFoundError("Document no longer exists.")

        extracted_text = extract_text(document.storage_key)

        if not extracted_text.strip():
            raise ValueError(
                "PDF contains no extractable text. OCR may be required."
            )

        complete_job(
            db,
            job_id,
            lease,
            extracted_text,
        )

        logger.info("Successfully processed job %s", job_id)

    except Exception as exc:
        logger.exception("Processing failed for job %s", job_id)

        try:
            fail_job(
                db,
                job_id,
                lease,
                f"{type(exc).__name__}: {exc}",
            )
        except RuntimeError:
            logger.warning(
                "Could not record failure for job %s. "
                "Its lease or document state may have changed.",
                job_id,
            )

    return True


def recover_expired_jobs(db: Session) -> int:
    """Recover jobs abandoned by workers whose leases expired."""
    return recover_expired_jobs_repository(db)

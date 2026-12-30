
import uuid

from sqlalchemy.orm import Session

from app.models.document import Document
from sqlalchemy import update
from app.models.processing_job import ProcessingJob


def create_document(
    db: Session,
    owner_id: uuid.UUID,
    original_filename: str,
    storage_key: str,
    content_type: str,
    size_bytes: int,
) -> Document:

    document = Document(
        owner_id=owner_id,
        original_filename=original_filename,
        storage_key=storage_key,
        content_type=content_type,
        size_bytes=size_bytes,
    )

    try:
        # Add the document first.
        db.add(document)
        db.flush()

        # Create its processing job using the generated document ID.
        job = ProcessingJob(
            document_id=document.id,
            status="queued",
            attempts=0,
            max_attempts=3,
        )

        db.add(job)

        # Save both records together.
        db.commit()
        db.refresh(document)

        return document

    except Exception:
        db.rollback()
        raise


def get_user_documents(db, owner_id):
    return (
        db.query(Document)
        .filter(
            Document.owner_id == owner_id,
            Document.status != "deleting",
        )
        .order_by(Document.created_at.desc())
        .all()
    )


def get_user_document(
    db: Session,
    document_id: uuid.UUID,
    owner_id: uuid.UUID,
) -> Document | None:
    return (
        db.query(Document)
        .filter(
            Document.id == document_id,
            Document.owner_id == owner_id,
        )
        .first()
    )


def delete_user_document(
    db: Session,
    document: Document,
) -> None:
    db.delete(document)
    db.commit()

def claim_document_for_deletion(db, document_id, owner_id):
    result = db.execute(
        update(Document)
        .where(
            Document.id == document_id,
            Document.owner_id == owner_id,
            Document.status.in_([
                "uploaded",
                "processing",
                "ready",
                "failed",
                "deletion_failed",
            ]),
        )
        .values(status="deleting")
    )
    db.commit()
    return result.rowcount == 1


def mark_document_deletion_failed(db, document_id, owner_id):
    result = db.execute(
        update(Document)
        .where(
            Document.id == document_id,
            Document.owner_id == owner_id,
            Document.status == "deleting",
        )
        .values(status="deletion_failed")
    )
    db.commit()
    return result.rowcount == 1
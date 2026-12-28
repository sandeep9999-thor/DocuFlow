
import uuid

from sqlalchemy.orm import Session

from app.models.document import Document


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

    db.add(document)
    db.commit()
    db.refresh(document)

    return document


def get_user_documents(
    db: Session,
    owner_id: uuid.UUID,
) -> list[Document]:
    return (
        db.query(Document)
        .filter(Document.owner_id == owner_id)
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

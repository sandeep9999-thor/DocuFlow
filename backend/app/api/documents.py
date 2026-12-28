
import uuid
from pathlib import Path

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.repositories.document import (
    create_document,
    get_user_documents,
    get_user_document,
    delete_user_document,
)
from app.schemas.document import DocumentResponse
from app.services.storage import save_pdf, delete_pdf


router = APIRouter(prefix="/documents", tags=["Documents"])


@router.get("/", response_model=list[DocumentResponse])
def list_documents(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return get_user_documents(db, current_user.id)


@router.post(
    "/upload",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Filename is required.",
        )

    original_filename = Path(
        file.filename.replace("\\", "/")
    ).name[:255]

    if not original_filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files are accepted.",
        )

    storage_key = None

    try:
        storage_key, file_size = await save_pdf(file)

        document = create_document(
            db=db,
            owner_id=current_user.id,
            original_filename=original_filename,
            storage_key=storage_key,
            content_type="application/pdf",
            size_bytes=file_size,
        )

        return document

    except ValueError as exc:
        raise HTTPException(
            status_code=(
                status.HTTP_413_CONTENT_TOO_LARGE
                if "10 MB" in str(exc)
                else status.HTTP_400_BAD_REQUEST
            ),
            detail=str(exc),
        )

    except SQLAlchemyError:
        db.rollback()

        if storage_key is not None:
            delete_pdf(storage_key)

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save document information.",
        )


@router.get("/{document_id}", response_model=DocumentResponse)
def read_document(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    document = get_user_document(
        db,
        document_id,
        current_user.id,
    )

    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    return document


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_document(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    document = get_user_document(
        db,
        document_id,
        current_user.id,
    )

    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    # Stage 1: Mark the document as deleting.
    try:
        document.status = "deleting"
        db.commit()

    except SQLAlchemyError:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not prepare document deletion.",
        )

    # Stage 2: Delete the physical PDF.
    try:
        delete_pdf(document.storage_key)

    except (OSError, ValueError):
        # Keep the database record in "deleting" state.
        # A later retry can attempt the deletion again.
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not delete the stored PDF. Please retry.",
        )

    # Stage 3: Delete the database record.
    try:
        delete_user_document(db, document)

    except SQLAlchemyError:
        db.rollback()

        # The record remains in "deleting" state.
        # A retry can safely continue because missing files
        # are treated as already deleted by delete_pdf().

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The PDF was deleted, but its database record could not be removed. Please retry.",
        )

    return Response(status_code=status.HTTP_204_NO_CONTENT)


import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.db.base import Base
from app.db.session import get_db
from app.models.document import Document
from app.models.user import User
from app.services import storage
from app.api import documents as documents_api
from app.repositories.document import claim_document_for_deletion
from app.models.processing_job import ProcessingJob
from sqlalchemy.exc import SQLAlchemyError
from app.repositories import document as document_repository

@pytest.fixture
def test_environment():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as client:
            yield client, TestingSessionLocal
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def register_and_login(client, email):
    registration = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
        },
    )
    assert registration.status_code == 201

    login = client.post(
        "/auth/login",
        json={
            "email": email,
            "password": "StrongPassword123!",
        },
    )
    assert login.status_code == 200

    return login.json()["access_token"]


def create_test_document(session_factory, owner_id):
    with session_factory() as db:
        document = Document(
            owner_id=uuid.UUID(owner_id),
            original_filename="test.pdf",
            storage_key=f"{uuid.uuid4()}.pdf",
            content_type="application/pdf",
            size_bytes=1024,
        )

        db.add(document)
        db.commit()
        db.refresh(document)

        return str(document.id)


def test_user_can_list_only_own_documents(test_environment):
    client, session_factory = test_environment

    token_a = register_and_login(client, "usera@example.com")
    token_b = register_and_login(client, "userb@example.com")

    # Retrieve user IDs from their profiles.
    user_a = client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {token_a}"},
    ).json()

    user_b = client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {token_b}"},
    ).json()

    document_a = create_test_document(session_factory, user_a["id"])
    create_test_document(session_factory, user_b["id"])

    response = client.get(
        "/documents/",
        headers={"Authorization": f"Bearer {token_a}"},
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == document_a


def test_user_cannot_read_another_users_document(test_environment):
    client, session_factory = test_environment

    token_a = register_and_login(client, "reader@example.com")
    token_b = register_and_login(client, "owner@example.com")

    user_b = client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {token_b}"},
    ).json()

    document_b = create_test_document(session_factory, user_b["id"])

    response = client.get(
        f"/documents/{document_b}",
        headers={"Authorization": f"Bearer {token_a}"},
    )

    assert response.status_code == 404


def test_user_cannot_delete_another_users_document(test_environment):
    client, session_factory = test_environment

    token_a = register_and_login(client, "deleter@example.com")
    token_b = register_and_login(client, "documentowner@example.com")

    user_b = client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {token_b}"},
    ).json()

    document_b = create_test_document(session_factory, user_b["id"])

    response = client.delete(
        f"/documents/{document_b}",
        headers={"Authorization": f"Bearer {token_a}"},
    )

    assert response.status_code == 404

    # Confirm that the original document still exists.
    with session_factory() as db:
        existing_document = db.query(Document).filter(
            Document.id == uuid.UUID(document_b)
        ).first()

        assert existing_document is not None


def test_document_list_requires_authentication(test_environment):
    client, session_factory = test_environment

    response = client.get("/documents/")

    assert response.status_code == 401
    

def test_user_can_read_own_document(test_environment):
    client, session_factory = test_environment

    token = register_and_login(client, "readerown@example.com")

    user = client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {token}"},
    ).json()

    document_id = create_test_document(session_factory, user["id"])

    response = client.get(
        f"/documents/{document_id}",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["id"] == document_id


def test_user_can_delete_own_document(test_environment):
    client, session_factory = test_environment

    token = register_and_login(client, "deleteown@example.com")

    user = client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {token}"},
    ).json()

    document_id = create_test_document(session_factory, user["id"])

    response = client.delete(
        f"/documents/{document_id}",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 204

    with session_factory() as db:
        document = db.query(Document).filter(
            Document.id == uuid.UUID(document_id)
        ).first()

        assert document is None

def test_user_can_upload_valid_pdf(test_environment, tmp_path, monkeypatch):
    client, session_factory = test_environment

    monkeypatch.setattr(storage, "STORAGE_DIR", tmp_path)

    token = register_and_login(client, "upload@example.com")

    pdf_content = b"%PDF-1.4\nSample PDF content"

    response = client.post(
        "/documents/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={
            "file": ("sample.pdf", pdf_content, "application/pdf")
        },
    )

    assert response.status_code == 201

    data = response.json()

    assert data["original_filename"] == "sample.pdf"
    assert data["content_type"] == "application/pdf"
    assert data["size_bytes"] == len(pdf_content)
    assert data["status"] == "uploaded"

    # Verify that the file was actually stored.
    with session_factory() as db:
        document = db.query(Document).filter(
            Document.id == uuid.UUID(data["id"])
        ).first()

        assert document is not None
        assert (tmp_path / document.storage_key).exists()
        
        # Verify that exactly one processing job was created.
        jobs = db.query(ProcessingJob).filter(
            ProcessingJob.document_id == document.id
        ).all()

        assert len(jobs) == 1
        assert jobs[0].status == "queued"
        assert jobs[0].attempts == 0
        assert jobs[0].max_attempts == 3

def test_upload_rejects_non_pdf_extension(
    test_environment, tmp_path, monkeypatch
):
    client, _ = test_environment

    monkeypatch.setattr(storage, "STORAGE_DIR", tmp_path)

    token = register_and_login(client, "wrongextension@example.com")

    response = client.post(
        "/documents/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={
            "file": ("sample.txt", b"Some text", "text/plain")
        },
    )

    assert response.status_code == 400


def test_upload_rejects_invalid_pdf_content(
    test_environment, tmp_path, monkeypatch
):
    client, _ = test_environment

    monkeypatch.setattr(storage, "STORAGE_DIR", tmp_path)

    token = register_and_login(client, "invalidpdf@example.com")

    response = client.post(
        "/documents/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={
            "file": ("fake.pdf", b"This is not a PDF", "application/pdf")
        },
    )

    assert response.status_code == 400

    # Invalid uploads must not leave files behind.
    assert list(tmp_path.iterdir()) == []


def test_upload_rejects_oversized_pdf(
    test_environment, tmp_path, monkeypatch
):
    client, _ = test_environment

    monkeypatch.setattr(storage, "STORAGE_DIR", tmp_path)
    monkeypatch.setattr(storage, "MAX_FILE_SIZE", 10)

    token = register_and_login(client, "largefile@example.com")

    pdf_content = b"%PDF-1.4\n" + b"x" * 20

    response = client.post(
        "/documents/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={
            "file": ("large.pdf", pdf_content, "application/pdf")
        },
    )

    assert response.status_code == 413

    # Oversized uploads must not leave files behind.
    assert list(tmp_path.iterdir()) == []


def test_upload_requires_authentication(test_environment):
    client, _ = test_environment

    response = client.post(
        "/documents/upload",
        files={
            "file": ("sample.pdf", b"%PDF-1.4\nSample", "application/pdf")
        },
    )

    assert response.status_code == 401


def test_user_cannot_access_another_users_uploaded_document(
    test_environment, tmp_path, monkeypatch
):
    client, _ = test_environment

    monkeypatch.setattr(storage, "STORAGE_DIR", tmp_path)

    token_a = register_and_login(client, "uploadera@example.com")
    token_b = register_and_login(client, "uploaderb@example.com")

    upload_response = client.post(
        "/documents/upload",
        headers={"Authorization": f"Bearer {token_b}"},
        files={
            "file": ("private.pdf", b"%PDF-1.4\nPrivate content", "application/pdf")
        },
    )

    assert upload_response.status_code == 201

    document_id = upload_response.json()["id"]

    response = client.get(
        f"/documents/{document_id}",
        headers={"Authorization": f"Bearer {token_a}"},
    )

    assert response.status_code == 404
    


def test_user_can_delete_uploaded_pdf(
    test_environment, tmp_path, monkeypatch
):
    client, session_factory = test_environment

    monkeypatch.setattr(storage, "STORAGE_DIR", tmp_path)

    token = register_and_login(client, "physicaldelete@example.com")

    # Upload a PDF.
    upload_response = client.post(
        "/documents/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={
            "file": (
                "delete-me.pdf",
                b"%PDF-1.4\nSample PDF content",
                "application/pdf",
            )
        },
    )

    assert upload_response.status_code == 201

    document_id = upload_response.json()["id"]

    # Retrieve the internal storage key.
    with session_factory() as db:
        document = db.query(Document).filter(
            Document.id == uuid.UUID(document_id)
        ).first()

        storage_key = document.storage_key

    stored_file = tmp_path / storage_key

    assert stored_file.exists()

    # Delete the document through the API.
    delete_response = client.delete(
        f"/documents/{document_id}",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert delete_response.status_code == 204

    # Verify physical file deletion.
    assert not stored_file.exists()

    # Verify database record deletion.
    with session_factory() as db:
        document = db.query(Document).filter(
            Document.id == uuid.UUID(document_id)
        ).first()

        assert document is None


def test_user_can_retry_delete_after_storage_failure(
    test_environment, tmp_path, monkeypatch
):
    client, session_factory = test_environment

    monkeypatch.setattr(storage, "STORAGE_DIR", tmp_path)

    token = register_and_login(client, "retrydelete@example.com")

    # 1. Upload a PDF.
    upload_response = client.post(
        "/documents/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={
            "file": (
                "retry-me.pdf",
                b"%PDF-1.4\nSample PDF content",
                "application/pdf",
            )
        },
    )

    assert upload_response.status_code == 201

    document_id = upload_response.json()["id"]

    # 2. Retrieve its storage information.
    with session_factory() as db:
        document = db.query(Document).filter(
            Document.id == uuid.UUID(document_id)
        ).first()

        storage_key = document.storage_key

    stored_file = tmp_path / storage_key

    assert stored_file.exists()

    # 3. Simulate a storage deletion failure.
    def simulate_storage_failure(storage_key):
        raise PermissionError("Simulated file deletion failure.")

    monkeypatch.setattr(
        documents_api,
        "delete_pdf",
        simulate_storage_failure,
    )

    first_delete = client.delete(
        f"/documents/{document_id}",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert first_delete.status_code == 500

    # 4. Verify that the database record remains.
    with session_factory() as db:
        document = db.query(Document).filter(
            Document.id == uuid.UUID(document_id)
        ).first()

        assert document is not None
        assert document.status == "deletion_failed"

    # The physical PDF must still exist.
    assert stored_file.exists()

    # 5. Restore the real deletion function.
    monkeypatch.setattr(
        documents_api,
        "delete_pdf",
        storage.delete_pdf,
    )

    # 6. Retry deletion.
    second_delete = client.delete(
        f"/documents/{document_id}",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert second_delete.status_code == 204

    # 7. Verify complete deletion.
    assert not stored_file.exists()

    with session_factory() as db:
        document = db.query(Document).filter(
            Document.id == uuid.UUID(document_id)
        ).first()

        assert document is None

def test_document_being_deleted_is_hidden_from_list(
    test_environment,
):
    client, session_factory = test_environment
    token = register_and_login(client, "hidden@example.com")

    upload_response = client.post(
        "/documents/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={
            "file": (
                "hidden.pdf",
                b"%PDF-1.4\nSample PDF content",
                "application/pdf",
            )
        },
    )
    assert upload_response.status_code == 201
    document_id = upload_response.json()["id"]

    with session_factory() as db:
        document = db.query(Document).filter(
            Document.id == uuid.UUID(document_id)
        ).first()
        document.status = "deleting"
        db.commit()

    response = client.get(
        "/documents/",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert all(item["id"] != document_id for item in response.json())
    
def test_document_being_deleted_cannot_be_read(
    test_environment,
):
    client, session_factory = test_environment
    token = register_and_login(client, "unreadable@example.com")

    upload_response = client.post(
        "/documents/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={
            "file": (
                "unreadable.pdf",
                b"%PDF-1.4\nSample PDF content",
                "application/pdf",
            )
        },
    )
    assert upload_response.status_code == 201
    document_id = upload_response.json()["id"]

    with session_factory() as db:
        document = db.query(Document).filter(
            Document.id == uuid.UUID(document_id)
        ).first()
        document.status = "deleting"
        db.commit()

    response = client.get(
        f"/documents/{document_id}",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Document is currently being deleted."
    )
def test_document_deletion_can_only_be_claimed_once(test_environment):
    client, session_factory = test_environment
    token = register_and_login(client, "claimonce@example.com")

    upload_response = client.post(
        "/documents/upload",
        headers={"Authorization": f"Bearer {token}"},
        files={
            "file": (
                "claim.pdf",
                b"%PDF-1.4\nSample PDF content",
                "application/pdf",
            )
        },
    )
    assert upload_response.status_code == 201
    document_id = uuid.UUID(upload_response.json()["id"])

    with session_factory() as db:
        document = db.query(Document).filter(
            Document.id == document_id
        ).first()
        owner_id = document.owner_id

        first_claim = claim_document_for_deletion(
            db, document_id, owner_id
        )
        second_claim = claim_document_for_deletion(
            db, document_id, owner_id
        )

    assert first_claim is True
    assert second_claim is False
    
def test_document_creation_rolls_back_if_job_creation_fails(
    test_environment, monkeypatch
):
    client, session_factory = test_environment

    # Create a user.
    register_and_login(client, "rollback@example.com")

    with session_factory() as db:
        user = db.query(User).filter(
            User.email == "rollback@example.com"
        ).first()

        assert user is not None

        # Simulate a processing-job creation failure.
        def simulate_job_failure(*args, **kwargs):
            raise SQLAlchemyError("Simulated job creation failure.")

        monkeypatch.setattr(
            document_repository,
            "ProcessingJob",
            simulate_job_failure,
        )

        # Document creation should fail and roll back.
        with pytest.raises(SQLAlchemyError):
            document_repository.create_document(
                db=db,
                owner_id=user.id,
                original_filename="rollback.pdf",
                storage_key=f"{uuid.uuid4()}.pdf",
                content_type="application/pdf",
                size_bytes=1024,
            )

        # Confirm that no document was left in the database.
        document_count = db.query(Document).filter(
            Document.owner_id == user.id
        ).count()

        assert document_count == 0
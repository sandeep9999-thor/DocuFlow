import uuid
from datetime import datetime, timedelta, timezone
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.models.document import Document
from app.models.processing_job import ProcessingJob
from app.models.user import User
from app.repositories.processing_job import claim_next_job
from app.services import worker



@pytest.fixture
def db_session():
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

    db = TestingSessionLocal()

    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_worker_returns_false_when_no_jobs_available(
    db_session,
    monkeypatch,
):
    monkeypatch.setattr(
        worker,
        "claim_next_job",
        lambda db: None,
    )

    assert worker.process_next_job(db_session) is False


def test_worker_processes_pdf_successfully(
    db_session,
    monkeypatch,
):
    user = User(
        email="worker@example.com",
        password_hash="test-hash",
    )

    db_session.add(user)
    db_session.flush()

    document = Document(
        owner_id=user.id,
        original_filename="sample.pdf",
        storage_key=f"{uuid.uuid4()}.pdf",
        content_type="application/pdf",
        size_bytes=1024,
        status="uploaded",
    )

    db_session.add(document)
    db_session.flush()

    job = ProcessingJob(
        document_id=document.id,
        status="queued",
        attempts=0,
        max_attempts=3,
    )

    db_session.add(job)
    db_session.commit()

    monkeypatch.setattr(
        worker,
        "extract_text",
        lambda storage_key: "This is extracted PDF text.",
    )

    result = worker.process_next_job(db_session)

    db_session.refresh(document)
    db_session.refresh(job)

    assert result is True
    assert document.status == "ready"
    assert document.extracted_text == "This is extracted PDF text."
    assert document.extracted_at is not None

    assert job.status == "completed"
    assert job.attempts == 1
    assert job.locked_until is None
def test_worker_schedules_retry_when_extraction_fails(
    db_session,
    monkeypatch,
):
    user = User(
        email="failure@example.com",
        password_hash="test-hash",
    )

    db_session.add(user)
    db_session.flush()

    document = Document(
        owner_id=user.id,
        original_filename="broken.pdf",
        storage_key=f"{uuid.uuid4()}.pdf",
        content_type="application/pdf",
        size_bytes=1024,
        status="uploaded",
    )

    db_session.add(document)
    db_session.flush()

    job = ProcessingJob(
        document_id=document.id,
        status="queued",
        attempts=0,
        max_attempts=3,
    )

    db_session.add(job)
    db_session.commit()

    def fail_extraction(storage_key):
        raise ValueError("PDF extraction failed.")

    monkeypatch.setattr(
        worker,
        "extract_text",
        fail_extraction,
    )

    result = worker.process_next_job(db_session)

    db_session.refresh(document)
    db_session.refresh(job)

    assert result is True
    assert document.status == "processing"
    assert job.status == "queued"
    assert job.attempts == 1
    assert job.locked_until is None
    assert job.last_error == "ValueError: PDF extraction failed."
    assert job.available_at > datetime.now(timezone.utc).replace(tzinfo=None)

def test_worker_marks_job_failed_after_max_attempts(
    db_session,
    monkeypatch,
):
    user = User(
        email="permanent-failure@example.com",
        password_hash="test-hash",
    )

    db_session.add(user)
    db_session.flush()

    document = Document(
        owner_id=user.id,
        original_filename="broken.pdf",
        storage_key=f"{uuid.uuid4()}.pdf",
        content_type="application/pdf",
        size_bytes=1024,
        status="uploaded",
    )

    db_session.add(document)
    db_session.flush()

    job = ProcessingJob(
        document_id=document.id,
        status="queued",
        attempts=0,
        max_attempts=1,
    )

    db_session.add(job)
    db_session.commit()

    monkeypatch.setattr(
        worker,
        "extract_text",
        lambda storage_key: (_ for _ in ()).throw(
            ValueError("PDF extraction failed.")
        ),
    )

    result = worker.process_next_job(db_session)

    db_session.refresh(document)
    db_session.refresh(job)

    assert result is True
    assert document.status == "failed"
    assert job.status == "failed"
    assert job.attempts == 1
    assert job.locked_until is None
    assert job.last_error == "ValueError: PDF extraction failed."

def test_worker_recovers_expired_job(db_session):
    user = User(
        email="recovery@example.com",
        password_hash="test-hash",
    )

    db_session.add(user)
    db_session.flush()

    document = Document(
        owner_id=user.id,
        original_filename="recovery.pdf",
        storage_key=f"{uuid.uuid4()}.pdf",
        content_type="application/pdf",
        size_bytes=1024,
        status="processing",
    )

    db_session.add(document)
    db_session.flush()

    job = ProcessingJob(
        document_id=document.id,
        status="processing",
        attempts=1,
        max_attempts=3,
        locked_until=datetime.now(timezone.utc).replace(
            tzinfo=None
        ) - timedelta(minutes=10),
    )

    db_session.add(job)
    db_session.commit()

    recovered = worker.recover_expired_jobs(db_session)

    db_session.refresh(job)

    assert recovered == 1
    assert job.status == "queued"
    assert job.locked_until is None
    assert job.attempts == 1

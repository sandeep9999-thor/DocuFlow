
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
            storage_key=f"test/{uuid.uuid4()}.pdf",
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


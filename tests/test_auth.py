
import pytest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.db.base import Base
from app.db.session import get_db
from app.models.user import User


@pytest.fixture
def client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool
    )

    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False
    )

    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_register_user(client):
    response = client.post(
        "/auth/register",
        json={
            "email": "test@example.com",
            "password": "StrongPassword123!"
        }
    )

    assert response.status_code == 201
    assert response.json()["email"] == "test@example.com"


def test_duplicate_registration(client):
    data = {
        "email": "test@example.com",
        "password": "StrongPassword123!"
    }

    client.post("/auth/register", json=data)

    response = client.post("/auth/register", json=data)

    assert response.status_code == 409


def test_login_success(client):
    client.post(
        "/auth/register",
        json={
            "email": "test@example.com",
            "password": "StrongPassword123!"
        }
    )

    response = client.post(
        "/auth/login",
        json={
            "email": "test@example.com",
            "password": "StrongPassword123!"
        }
    )

    assert response.status_code == 200
    assert "access_token" in response.json()


def test_login_wrong_password(client):
    client.post(
        "/auth/register",
        json={
            "email": "test@example.com",
            "password": "StrongPassword123!"
        }
    )

    response = client.post(
        "/auth/login",
        json={
            "email": "test@example.com",
            "password": "WrongPassword123!"
        }
    )

    assert response.status_code == 401


def test_profile_with_valid_token(client):
    client.post(
        "/auth/register",
        json={
            "email": "test@example.com",
            "password": "StrongPassword123!"
        }
    )

    login = client.post(
        "/auth/login",
        json={
            "email": "test@example.com",
            "password": "StrongPassword123!"
        }
    )

    token = login.json()["access_token"]

    response = client.get(
        "/users/me",
        headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200
    assert response.json()["email"] == "test@example.com"


def test_profile_without_token(client):
    response = client.get("/users/me")

    assert response.status_code == 401


def test_profile_with_invalid_token(client):
    response = client.get(
        "/users/me",
        headers={"Authorization": "Bearer wrong-token"}
    )

    assert response.status_code == 401

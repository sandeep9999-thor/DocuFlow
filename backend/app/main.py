
from fastapi import FastAPI

from app.api.routes import router
from app.api.auth import router as auth_router
from app.core.config import settings
from app.api.users import router as users_router
from app.api.documents import router as documents_router


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Secure, Reliable AI Document Processing Platform"
)

app.include_router(router)
app.include_router(auth_router)
app.include_router(users_router)
app.include_router(documents_router)

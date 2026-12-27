
from fastapi import FastAPI

from app.api.routes import router
from app.api.auth import router as auth_router
from app.core.config import settings


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Secure, Reliable AI Document Processing Platform"
)

app.include_router(router)
app.include_router(auth_router)

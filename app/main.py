from typing import Annotated
from fastapi import FastAPI, Path
from fastapi.middleware.cors import CORSMiddleware
from app.config import get_settings
from app.routers import attachments, projects, tasks

settings = get_settings()

# Constantes de almacenamiento (en el Subcapítulo 3.5 las llevaremos a .env con pydantic-settings)

# UPLOAD_DIR = FilePath("uploads/pdfs")
# UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
# MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB máximo


app = FastAPI(
    title=settings.app_name,
    version=settings.api_version,
    debug=settings.debug,
)

origins = ["http://localhost:5500"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
MAX_FILE_SIZE_BYTES = settings.max_upload_size_mb * 1024 * 1024

app.include_router(tasks.router)
app.include_router(projects.router)
app.include_router(attachments.router)

# Alias reutilizables con Annotated para validar IDs positivos en las rutas


@app.get("/health", tags=["System"])
async def health_check() -> dict:
    """Return service status and active environment configuration."""
    return {
        "status": "ok",
        "app_name": settings.app_name,
        "version": settings.api_version,
        "environment": settings.environment,
        "max_upload_size_mb": settings.max_upload_size_mb,
    }

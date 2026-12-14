from datetime import datetime, timezone
from pathlib import Path as FilePath
from typing import Annotated
import uuid

from fastapi import APIRouter, File, HTTPException, Path, UploadFile, status


from app.annotates import AttachmentIdPath
from app.mock_db import TASKS
from app.routers import tasks
from app.schemas import AttachmentPublic

from app.config import get_settings

settings = get_settings()
MAX_FILE_SIZE_BYTES = settings.max_upload_size_mb * 1024 * 1024


router = APIRouter(
    prefix="/attachments",
    tags=["Attachments"],
    responses={404: {"description": "Attachment not found"}},
)





@router.post(
    "/tasks/{task_id}/attachments",
    response_model=AttachmentPublic,
    status_code=status.HTTP_201_CREATED,
    tags=["Attachments"],
)
async def upload_task_attachment(
    task_id: tasks.TaskIdPath,
    file: Annotated[
        UploadFile,
        File(description="PDF document (technical spec or evidence, max 5 MB)"),
    ],
) -> dict:
    """Attach a validated PDF file to an existing task."""
    # 0. Verificar que la tarea destino existe
    target_task = next((t for t in TASKS if t["id"] == task_id), None)
    if not target_task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task with id {task_id} not found",
        )

    # 1ª Barrera: Validar tipo MIME y extensión .pdf
    safe_original_name = FilePath(file.filename or "document.pdf").name
    if (
        file.content_type != "application/pdf"
        or not safe_original_name.lower().endswith(".pdf")
    ):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only valid PDF files (application/pdf) are allowed",
        )

    # Leer los bytes de forma asíncrona sin bloquear el Event Loop
    content = await file.read()

    # 2ª Barrera: Controlar tamaño máximo permitido (máx. 5 MB y no vacío)
    file_size = len(content)
    if file_size == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded PDF file cannot be empty",
        )
    if file_size > MAX_FILE_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds the maximum allowed size of {MAX_FILE_SIZE_BYTES // (1024 * 1024)} MB",
        )

    # 3ª Barrera: Verificar Magic Bytes reales de un documento PDF (%PDF-)
    if not content.startswith(b"%PDF-"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid PDF file signature (corrupted or spoofed file)",
        )

    # 4ª Barrera: Renombrar con UUID4 para evitar Path Traversal y colisiones en disco
    stored_filename = f"task_{task_id}_{uuid.uuid4().hex}.pdf"
    destination_path = settings.upload_dir / stored_filename
    destination_path.write_bytes(content)

    # Registrar los metadatos en la lista de adjuntos de la tarea
    attachment_id = len(target_task["attachments"]) + 1
    attachment_record = {
        "id": attachment_id,
        "task_id": task_id,
        "original_filename": safe_original_name,
        "stored_filename": stored_filename,
        "content_type": file.content_type,
        "file_size_bytes": file_size,
        "uploaded_at": datetime.now(timezone.utc),
    }
    target_task["attachments"].append(attachment_record)
    return attachment_record


@router.get(
    "/tasks/{task_id}/attachments",
    response_model=list[AttachmentPublic],
    tags=["Attachments"],
)
async def get_attachments(task_id: tasks.TaskIdPath) -> list[AttachmentPublic]:
    """Retrieve the attachments of a task by its unique ID"""
    task = await tasks.get_task_by_id(task_id)
    return task["attachments"]


@router.delete(
    "/tasks/{task_id}/attachments/{attachment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Attachments"],
)
async def delete_attachment(
    task_id: tasks.TaskIdPath,
    attachment_id: AttachmentIdPath,
) -> None:
    """Delete a attachment by ID. Returns 204 No Content with an empty body."""
    task = await tasks.get_task_by_id(task_id)
    for index, attach in enumerate(task["attachments"]):
        if attach["id"] == attachment_id:
            file_to_remove = settings.upload_dir / attach["stored_filename"]
            file_to_remove.unlink(missing_ok=True)
            task["attachments"].pop(index)
            return

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Attachment with id {attachment_id} not found for task {task_id}",
    )

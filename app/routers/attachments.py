import uuid
from pathlib import Path as FilePath
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile, status
from sqlmodel import select

from app.annotates import AttachmentIdPath
from app.config import get_settings
from app.database import SessionDep
from app.dependencies import TaskDep, TaskIdPath
from app.models import Attachment, utc_now
from app.routers import tasks
from app.schemas import AttachmentPublic

settings = get_settings()
MAX_FILE_SIZE_BYTES = settings.max_upload_size_mb * 1024 * 1024


router = APIRouter(
    prefix="/tasks/{task_id}/attachments",
    tags=["Attachments"],
    responses={404: {"description": "Attachment not found"}},
)


@router.post(
    "",
    response_model=AttachmentPublic,
    status_code=status.HTTP_201_CREATED,
    tags=["Attachments"],
)
async def upload_task_attachment(
    task: TaskDep,
    file: Annotated[
        UploadFile,
        File(description="PDF document (technical spec or evidence, max 5 MB)"),
    ],
    session: SessionDep,
) -> Attachment:
    """Attach a validated PDF file to an existing task."""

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
    stored_filename = f"task_{task.id}_{uuid.uuid4().hex}.pdf"
    destination_path = settings.upload_dir / stored_filename
    destination_path.write_bytes(content)

    # Guardar en base de datos
    attachment_record = Attachment(
        task_id=task.id,
        original_filename=safe_original_name,
        stored_filename=stored_filename,
        content_type=file.content_type,
        file_size_bytes=file_size,
        uploaded_at=utc_now(),
    )
    session.add(attachment_record)
    session.commit()
    session.refresh()
    return attachment_record


@router.get(
    "",
    response_model=list[AttachmentPublic],
    tags=["Attachments"],
)
async def get_attachments(task: TaskDep, session: SessionDep) -> list[AttachmentPublic]:
    """Retrieve the attachments of a task by its unique ID"""
    return list(
        session.exec(select(Attachment).where(Attachment.task_id == task.id)).all()
    )


@router.delete(
    "/{attachment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Attachments"],
)
async def delete_attachment(
    task: TaskDep,
    attachment_id: AttachmentIdPath,
    session : SessionDep,
    
) -> None:
    """Delete a attachment by ID. Returns 204 No Content with an empty body."""
    stmt = select(Attachment).where(Attachment.id == attachment_id)
    attachment = session.exec(stmt).first()
    
    if attachment is None:
        raise HTTPException(
            status_code= status.HTTP_404_NOT_FOUND,
            detail= "Not found"
        )
    file_to_remove = settings.upload_dir / attachment.stored_filename
    file_to_remove.unlink(missin_ok=True)
    session.delete(attachment)
    session.commit()
    
    return None
    

  

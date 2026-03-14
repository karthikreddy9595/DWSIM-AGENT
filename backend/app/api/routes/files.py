"""File upload/download endpoints."""

import uuid
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse

from ...config import get_settings

router = APIRouter(prefix="/api/files", tags=["files"])


@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    session_id: str | None = None,
):
    """Upload a simulation file (.dwxmz, .dwxml, .dwsim)."""
    settings = get_settings()

    # Validate file extension
    if file.filename:
        ext = Path(file.filename).suffix.lower()
        if ext not in settings.storage.allowed_extensions:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid file type. Allowed: {settings.storage.allowed_extensions}",
            )

    # Generate file ID and path
    file_id = str(uuid.uuid4())
    upload_dir = Path(settings.storage.upload_dir).resolve()  # Convert to absolute path
    upload_dir.mkdir(parents=True, exist_ok=True)

    file_path = upload_dir / f"{file_id}{ext}"

    # Save file
    content = await file.read()
    if len(content) > settings.storage.max_file_size_mb * 1024 * 1024:
        raise HTTPException(
            status_code=400,
            detail=f"File too large. Max size: {settings.storage.max_file_size_mb}MB",
        )

    with open(file_path, "wb") as f:
        f.write(content)

    # TODO: Save file metadata to database

    return {
        "file_id": file_id,
        "filename": file.filename,
        "size": len(content),
        "session_id": session_id,
    }


@router.get("/{file_id}")
async def get_file_info(file_id: str):
    """Get file information."""
    # TODO: Look up file in database
    raise HTTPException(status_code=404, detail="File not found")


@router.get("/{file_id}/download")
async def download_file(file_id: str):
    """Download a file."""
    settings = get_settings()
    upload_dir = Path(settings.storage.upload_dir).resolve()

    # Find file with any extension
    for ext in settings.storage.allowed_extensions:
        file_path = upload_dir / f"{file_id}{ext}"
        if file_path.exists():
            return FileResponse(
                path=file_path,
                filename=f"simulation{ext}",
                media_type="application/octet-stream",
            )

    raise HTTPException(status_code=404, detail="File not found")


@router.delete("/{file_id}")
async def delete_file(file_id: str):
    """Delete an uploaded file."""
    settings = get_settings()
    upload_dir = Path(settings.storage.upload_dir).resolve()

    # Find and delete file
    for ext in settings.storage.allowed_extensions:
        file_path = upload_dir / f"{file_id}{ext}"
        if file_path.exists():
            file_path.unlink()
            # TODO: Remove from database
            return {"status": "deleted", "file_id": file_id}

    raise HTTPException(status_code=404, detail="File not found")


@router.post("/export/{session_id}")
async def export_simulation(
    session_id: str,
    format: str = "dwxmz",
):
    """Export current simulation to file."""
    # TODO: Implement simulation export
    raise HTTPException(status_code=501, detail="Not implemented")


@router.post("/export/{session_id}/results")
async def export_results(
    session_id: str,
    format: str = "csv",
):
    """Export simulation results to CSV/JSON."""
    # TODO: Implement results export
    raise HTTPException(status_code=501, detail="Not implemented")

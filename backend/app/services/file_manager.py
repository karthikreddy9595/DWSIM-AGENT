"""File management service."""

import logging
import os
import shutil
import uuid
from pathlib import Path
from typing import BinaryIO

from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.database import UploadedFile

logger = logging.getLogger(__name__)


class FileManager:
    """Service for managing uploaded and exported files."""

    ALLOWED_EXTENSIONS = {".dwxmz", ".dwxml", ".dwsim"}

    def __init__(
        self,
        db_session: AsyncSession | None = None,
        upload_dir: str = "./data/uploads",
        export_dir: str = "./data/exports",
        max_file_size: int = 100 * 1024 * 1024,  # 100 MB
    ):
        """Initialize the file manager.

        Args:
            db_session: SQLAlchemy async session (optional)
            upload_dir: Directory for uploaded files
            export_dir: Directory for exported files
            max_file_size: Maximum file size in bytes
        """
        self.db = db_session
        self.upload_dir = Path(upload_dir)
        self.export_dir = Path(export_dir)
        self.max_file_size = max_file_size

        # Ensure directories exist
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.export_dir.mkdir(parents=True, exist_ok=True)

    def validate_extension(self, filename: str) -> bool:
        """Check if file extension is allowed.

        Args:
            filename: Original filename

        Returns:
            True if extension is allowed
        """
        ext = Path(filename).suffix.lower()
        return ext in self.ALLOWED_EXTENSIONS

    def validate_size(self, size: int) -> bool:
        """Check if file size is within limits.

        Args:
            size: File size in bytes

        Returns:
            True if size is acceptable
        """
        return size <= self.max_file_size

    async def save_upload(
        self,
        file: BinaryIO,
        filename: str,
        session_id: str | None = None,
        metadata: dict | None = None,
    ) -> dict:
        """Save an uploaded file.

        Args:
            file: File-like object
            filename: Original filename
            session_id: Optional session ID to associate with
            metadata: Optional metadata

        Returns:
            Dict with file_id, filename, path
        """
        # Validate extension
        if not self.validate_extension(filename):
            raise ValueError(f"Invalid file type. Allowed: {self.ALLOWED_EXTENSIONS}")

        # Generate unique ID
        file_id = str(uuid.uuid4())
        ext = Path(filename).suffix.lower()
        stored_filename = f"{file_id}{ext}"
        file_path = self.upload_dir / stored_filename

        # Read and validate size
        content = file.read()
        if not self.validate_size(len(content)):
            raise ValueError(f"File too large. Maximum size: {self.max_file_size / (1024*1024):.0f} MB")

        # Save file
        with open(file_path, "wb") as f:
            f.write(content)

        logger.info(f"Saved uploaded file: {file_id} ({filename})")

        # Save to database if session available
        if self.db:
            db_file = UploadedFile(
                id=file_id,
                session_id=session_id,
                filename=stored_filename,
                original_filename=filename,
                file_type=ext.lstrip("."),
                file_size=len(content),
                file_path=str(file_path),
                metadata_=metadata or {},
            )
            self.db.add(db_file)
            await self.db.commit()

        return {
            "file_id": file_id,
            "filename": filename,
            "stored_filename": stored_filename,
            "path": str(file_path),
            "size": len(content),
            "type": ext.lstrip("."),
        }

    async def get_file_path(self, file_id: str) -> Path | None:
        """Get the path for a file by ID.

        Args:
            file_id: File ID

        Returns:
            Path object or None
        """
        # Check database first
        if self.db:
            result = await self.db.execute(
                select(UploadedFile).where(UploadedFile.id == file_id)
            )
            db_file = result.scalar_one_or_none()
            if db_file:
                return Path(db_file.file_path)

        # Fall back to searching by ID prefix
        for ext in self.ALLOWED_EXTENSIONS:
            path = self.upload_dir / f"{file_id}{ext}"
            if path.exists():
                return path

        # Also check exports
        for ext in self.ALLOWED_EXTENSIONS:
            path = self.export_dir / f"{file_id}{ext}"
            if path.exists():
                return path

        return None

    async def get_file_info(self, file_id: str) -> dict | None:
        """Get file information by ID.

        Args:
            file_id: File ID

        Returns:
            File info dict or None
        """
        if self.db:
            result = await self.db.execute(
                select(UploadedFile).where(UploadedFile.id == file_id)
            )
            db_file = result.scalar_one_or_none()
            if db_file:
                return db_file.to_dict()

        # Fall back to filesystem
        path = await self.get_file_path(file_id)
        if path:
            return {
                "id": file_id,
                "filename": path.name,
                "original_filename": path.name,
                "file_type": path.suffix.lstrip("."),
                "file_size": path.stat().st_size,
                "path": str(path),
            }

        return None

    async def delete_file(self, file_id: str) -> bool:
        """Delete a file.

        Args:
            file_id: File ID

        Returns:
            True if deleted
        """
        # Get path
        path = await self.get_file_path(file_id)

        # Delete from database
        if self.db:
            await self.db.execute(
                delete(UploadedFile).where(UploadedFile.id == file_id)
            )
            await self.db.commit()

        # Delete from filesystem
        if path and path.exists():
            path.unlink()
            logger.info(f"Deleted file: {file_id}")
            return True

        return False

    async def list_files(
        self,
        session_id: str | None = None,
        limit: int = 50,
    ) -> list[dict]:
        """List files, optionally filtered by session.

        Args:
            session_id: Optional session ID filter
            limit: Maximum number of files

        Returns:
            List of file info dicts
        """
        if self.db:
            query = select(UploadedFile).order_by(UploadedFile.created_at.desc())

            if session_id:
                query = query.where(UploadedFile.session_id == session_id)

            query = query.limit(limit)

            result = await self.db.execute(query)
            files = result.scalars().all()
            return [f.to_dict() for f in files]

        # Fall back to filesystem
        files = []
        for ext in self.ALLOWED_EXTENSIONS:
            for path in self.upload_dir.glob(f"*{ext}"):
                file_id = path.stem
                files.append({
                    "id": file_id,
                    "filename": path.name,
                    "original_filename": path.name,
                    "file_type": ext.lstrip("."),
                    "file_size": path.stat().st_size,
                })

        return files[:limit]

    async def save_export(
        self,
        content: bytes,
        filename: str,
        session_id: str | None = None,
    ) -> dict:
        """Save an exported file.

        Args:
            content: File content
            filename: Filename
            session_id: Optional session ID

        Returns:
            Dict with file_id and path
        """
        file_id = str(uuid.uuid4())
        ext = Path(filename).suffix.lower()
        if not ext:
            ext = ".dwxmz"

        stored_filename = f"{file_id}{ext}"
        file_path = self.export_dir / stored_filename

        with open(file_path, "wb") as f:
            f.write(content)

        logger.info(f"Saved export: {file_id} ({filename})")

        # Save to database if available
        if self.db:
            db_file = UploadedFile(
                id=file_id,
                session_id=session_id,
                filename=stored_filename,
                original_filename=filename,
                file_type=ext.lstrip("."),
                file_size=len(content),
                file_path=str(file_path),
                metadata_={"type": "export"},
            )
            self.db.add(db_file)
            await self.db.commit()

        return {
            "file_id": file_id,
            "filename": filename,
            "path": str(file_path),
            "size": len(content),
        }

    def cleanup_old_files(self, max_age_hours: int = 24) -> int:
        """Clean up old files.

        Args:
            max_age_hours: Maximum age in hours

        Returns:
            Number of files deleted
        """
        import time

        max_age_seconds = max_age_hours * 3600
        current_time = time.time()
        deleted = 0

        for directory in [self.upload_dir, self.export_dir]:
            for path in directory.iterdir():
                if path.is_file():
                    age = current_time - path.stat().st_mtime
                    if age > max_age_seconds:
                        path.unlink()
                        deleted += 1
                        logger.debug(f"Cleaned up old file: {path.name}")

        if deleted:
            logger.info(f"Cleaned up {deleted} old files")

        return deleted

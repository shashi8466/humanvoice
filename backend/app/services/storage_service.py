import os
import uuid
from pathlib import Path
from typing import Optional, Tuple
import aiofiles
from fastapi import UploadFile, HTTPException, status
from backend.app.config import settings, ON_VERCEL
from backend.app.services import supabase_storage


def _write_through(path: str) -> None:
    # Serverless instances have no background thread and lose their disk: store the file in the bucket now.
    if ON_VERCEL and supabase_storage.enabled():
        supabase_storage.upload(path)


class StorageService:
    @staticmethod
    def get_safe_path(category: str, filename: str) -> str:
        """
        Prevents path traversal attacks and returns clean absolute path.
        """
        base_dir = os.path.abspath(os.path.join(settings.STORAGE_DIR, category))
        os.makedirs(base_dir, exist_ok=True)
        # Sanitize filename
        clean_name = os.path.basename(filename)
        dest_path = os.path.abspath(os.path.join(base_dir, clean_name))
        if not dest_path.startswith(base_dir):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid file destination path.")
        return dest_path

    @staticmethod
    async def save_upload_file(upload_file: UploadFile, category: str, custom_prefix: str = "",
                               max_bytes: Optional[int] = None) -> Tuple[str, str]:
        """
        Streams an upload to storage in 1 MB chunks.
        - Enforces `max_bytes` WHILE streaming (an oversized upload never fills the disk) -> 413.
        - An interrupted/failed upload never leaves a partial file behind.
        Returns: (absolute_file_path, public_relative_url)
        """
        orig_ext = Path(upload_file.filename or "file.bin").suffix.lower()
        unique_name = f"{custom_prefix}{uuid.uuid4().hex}{orig_ext}"
        dest_path = StorageService.get_safe_path(category, unique_name)

        written = 0
        try:
            async with aiofiles.open(dest_path, "wb") as out_file:
                while content := await upload_file.read(1024 * 1024):
                    written += len(content)
                    if max_bytes and written > max_bytes:
                        raise HTTPException(
                            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            detail=f"File is larger than the {max_bytes // (1024 * 1024)} MB limit.")
                    await out_file.write(content)
        except HTTPException:
            StorageService.delete_file(dest_path)
            raise
        except Exception as e:
            StorageService.delete_file(dest_path)
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                                detail=f"Upload was interrupted or failed ({e}). Please upload the file again.")
        if written == 0:
            StorageService.delete_file(dest_path)
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The uploaded file is empty.")

        _write_through(dest_path)
        relative_url = f"/api/media/{category}/{unique_name}"
        return dest_path, relative_url

    @staticmethod
    def save_bytes(data: bytes, category: str, extension: str = ".mp3", prefix: str = "") -> Tuple[str, str]:
        """
        Saves binary bytes to storage.
        """
        unique_name = f"{prefix}{uuid.uuid4().hex}{extension}"
        dest_path = StorageService.get_safe_path(category, unique_name)

        with open(dest_path, "wb") as f:
            f.write(data)
        _write_through(dest_path)

        relative_url = f"/api/media/{category}/{unique_name}"
        return dest_path, relative_url

    @staticmethod
    def delete_file(file_path: str):
        if file_path and os.path.exists(file_path):
            try:
                os.remove(file_path)
            except Exception:
                pass
            supabase_storage.delete(file_path)


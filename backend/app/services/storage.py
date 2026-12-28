
import uuid
from pathlib import Path

from fastapi import UploadFile


# Project root / storage / documents
PROJECT_ROOT = Path(__file__).resolve().parents[3]
STORAGE_DIR = PROJECT_ROOT / "storage" / "documents"

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
CHUNK_SIZE = 1024 * 1024  # 1 MB


async def save_pdf(upload_file: UploadFile) -> tuple[str, int]:
    """
    Validate and save a PDF using a randomly generated filename.

    Returns:
        A tuple containing the storage key and file size.
    """

    STORAGE_DIR.mkdir(parents=True, exist_ok=True)

    storage_id = uuid.uuid4()
    storage_key = f"{storage_id}.pdf"

    final_path = STORAGE_DIR / storage_key
    temporary_path = STORAGE_DIR / f"{storage_id}.upload"

    total_size = 0
    first_chunk = True

    try:
        with temporary_path.open("xb") as destination:

            while True:
                chunk = await upload_file.read(CHUNK_SIZE)

                if not chunk:
                    break

                if first_chunk:
                    if not chunk.startswith(b"%PDF-"):
                        raise ValueError("Invalid PDF file.")

                    first_chunk = False

                total_size += len(chunk)

                if total_size > MAX_FILE_SIZE:
                    raise ValueError("PDF exceeds the 10 MB limit.")

                destination.write(chunk)

        if total_size == 0:
            raise ValueError("The uploaded file is empty.")

        temporary_path.replace(final_path)

        return storage_key, total_size

    except Exception:
        temporary_path.unlink(missing_ok=True)
        final_path.unlink(missing_ok=True)
        raise

    finally:
        await upload_file.close()


def delete_pdf(storage_key: str) -> None:
    """
    Delete a PDF from private storage using its internal storage key.
    """

    # Never allow a storage key to escape the storage directory.
    if Path(storage_key).name != storage_key:
        raise ValueError("Invalid storage key.")

    if not storage_key.endswith(".pdf"):
        raise ValueError("Invalid storage key.")

    file_path = STORAGE_DIR / storage_key
    file_path.unlink(missing_ok=True)

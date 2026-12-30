
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.services.storage import STORAGE_DIR


MAX_PDF_PAGES = 2000


def extract_text(storage_key: str) -> str:
    """
    Extract embedded text from a stored PDF.

    Returns the extracted text as a string.
    Raises an exception if the PDF cannot be processed.
    """

    # Validate the storage key before accessing the filesystem.
    if (
        not storage_key
        or Path(storage_key).name != storage_key
        or "\\" in storage_key
        or "/" in storage_key
        or not storage_key.lower().endswith(".pdf")
    ):
        raise ValueError("Invalid PDF storage key.")

    pdf_path = STORAGE_DIR / storage_key

    if not pdf_path.is_file():
        raise FileNotFoundError("Stored PDF was not found.")

    try:
        reader = PdfReader(str(pdf_path), strict=False)

        if reader.is_encrypted:
            raise ValueError("Encrypted PDFs are not supported.")

        if len(reader.pages) > MAX_PDF_PAGES:
            raise ValueError("PDF exceeds the maximum page limit.")

        extracted_pages = []

        for page in reader.pages:
            page_text = page.extract_text()

            if page_text:
                extracted_pages.append(page_text)

        return "\n\n".join(extracted_pages).strip()

    except PdfReadError as exc:
        raise ValueError("The PDF file is corrupted or unreadable.") from exc

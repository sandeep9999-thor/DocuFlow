
import pytest
from pypdf import PdfWriter

from app.services import pdf_extractor


def create_text_pdf(path):
    """Create a tiny PDF containing extractable text."""

    content = b"BT /F1 12 Tf 72 720 Td (Hello DocuFlow) Tj ET"

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (
            b"<< /Type /Page /Parent 2 0 R "
            b"/MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> "
            b"/Contents 5 0 R >>"
        ),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        (
            b"<< /Length " + str(len(content)).encode() +
            b" >>\nstream\n" + content + b"\nendstream"
        ),
    ]

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]

    for index, obj in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{index} 0 obj\n".encode())
        pdf.extend(obj)
        pdf.extend(b"\nendobj\n")

    xref_offset = len(pdf)

    pdf.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    pdf.extend(b"0000000000 65535 f \n")

    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode())

    pdf.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} "
            f"/Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF"
        ).encode()
    )

    path.write_bytes(pdf)


def test_extracts_text_from_valid_pdf(tmp_path, monkeypatch):
    pdf_path = tmp_path / "test.pdf"
    create_text_pdf(pdf_path)

    monkeypatch.setattr(pdf_extractor, "STORAGE_DIR", tmp_path)

    result = pdf_extractor.extract_text("test.pdf")

    assert "Hello DocuFlow" in result


def test_missing_pdf_raises_error(tmp_path, monkeypatch):
    monkeypatch.setattr(pdf_extractor, "STORAGE_DIR", tmp_path)

    with pytest.raises(FileNotFoundError):
        pdf_extractor.extract_text("missing.pdf")


def test_invalid_storage_key_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(pdf_extractor, "STORAGE_DIR", tmp_path)

    with pytest.raises(ValueError, match="Invalid PDF storage key"):
        pdf_extractor.extract_text("../outside.pdf")


def test_corrupted_pdf_raises_error(tmp_path, monkeypatch):
    (tmp_path / "broken.pdf").write_bytes(b"this is not a PDF")

    monkeypatch.setattr(pdf_extractor, "STORAGE_DIR", tmp_path)

    with pytest.raises(ValueError, match="corrupted or unreadable"):
        pdf_extractor.extract_text("broken.pdf")


def test_encrypted_pdf_is_rejected(tmp_path, monkeypatch):
    pdf_path = tmp_path / "encrypted.pdf"

    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.encrypt("test-password")

    with pdf_path.open("wb") as file:
        writer.write(file)

    monkeypatch.setattr(pdf_extractor, "STORAGE_DIR", tmp_path)

    with pytest.raises(ValueError, match="Encrypted PDFs"):
        pdf_extractor.extract_text("encrypted.pdf")


def test_blank_pdf_returns_empty_text(tmp_path, monkeypatch):
    pdf_path = tmp_path / "blank.pdf"

    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)

    with pdf_path.open("wb") as file:
        writer.write(file)

    monkeypatch.setattr(pdf_extractor, "STORAGE_DIR", tmp_path)

    result = pdf_extractor.extract_text("blank.pdf")

    assert result == ""

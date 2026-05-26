from io import BytesIO

from docx import Document as DocxDocument
from fastapi import HTTPException


DOCX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def extract_text_from_txt(file_bytes: bytes) -> str:
    try:
        return file_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=400,
            detail="Only UTF-8 text files are currently supported",
        ) from exc


def extract_text_from_docx(file_bytes: bytes) -> str:
    try:
        doc = DocxDocument(BytesIO(file_bytes))
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail="Could not read .docx file",
        ) from exc

    paragraphs = [
        paragraph.text.strip()
        for paragraph in doc.paragraphs
        if paragraph.text.strip()
    ]

    text = "\n\n".join(paragraphs).strip()

    if not text:
        raise HTTPException(
            status_code=400,
            detail=".docx file did not contain extractable text",
        )

    return text


def extract_document_text(filename: str, content_type: str | None, file_bytes: bytes) -> str:
    filename_lower = filename.lower()

    if filename_lower.endswith(".txt") or content_type == "text/plain":
        return extract_text_from_txt(file_bytes)

    if filename_lower.endswith(".docx") or content_type == DOCX_CONTENT_TYPE:
        return extract_text_from_docx(file_bytes)

    raise HTTPException(
        status_code=400,
        detail="Unsupported file type. Upload a .txt or .docx file.",
    )

from io import BytesIO

from docx import Document as DocxDocument
from fastapi import HTTPException
from pypdf import PdfReader

DOCX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
PDF_CONTENT_TYPE = "application/pdf"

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

def extract_text_from_pdf(file_bytes: bytes) -> str:
    try:
        reader = PdfReader(BytesIO(file_bytes))
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail="Could not read PDF file",
        ) from exc

    page_texts = []

    for page_number, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""

        if text.strip():
            page_texts.append(f"Page {page_number}\n{text.strip()}")

    text = "\n\n".join(page_texts).strip()

    if not text:
        raise HTTPException(
            status_code=400,
            detail="PDF did not contain extractable text. Scanned PDFs are not supported yet.",
        )

    return text

def extract_document_text(filename: str, content_type: str | None, file_bytes: bytes) -> str:
    filename_lower = filename.lower()

    if filename_lower.endswith(".txt") or content_type == "text/plain":
        return extract_text_from_txt(file_bytes)

    if filename_lower.endswith(".docx") or content_type == DOCX_CONTENT_TYPE:
        return extract_text_from_docx(file_bytes)

    if filename_lower.endswith(".pdf") or content_type == PDF_CONTENT_TYPE:
        return extract_text_from_pdf(file_bytes)

    raise HTTPException(
        status_code=400,
        detail="Unsupported file type. Upload a .txt, .docx, or text-based .pdf file.",
    )

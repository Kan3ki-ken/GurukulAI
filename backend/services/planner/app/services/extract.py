from __future__ import annotations

import io
import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# Keep prompts within a predictable budget. The agent slices further per call.
MAX_CHARS_PER_MATERIAL = 100_000
MAX_PAGES_PER_DOCUMENT = 300


@dataclass
class ExtractedMaterial:
    text: str
    status: str = "loaded"  # loaded | empty | unsupported | error
    pages: int | None = None
    error: str | None = None

    def capped(self, limit: int = MAX_CHARS_PER_MATERIAL) -> str:
        text = (self.text or "").strip()
        if len(text) <= limit:
            return text
        return text[:limit].rstrip() + "\n\n[Text truncated to fit the lesson context.]"


def _is_pdf(name: str, content_type: str) -> bool:
    return name.endswith(".pdf") or "pdf" in content_type


def _is_docx(name: str, content_type: str) -> bool:
    return name.endswith(".docx") or "wordprocessingml" in content_type


def _is_pptx(name: str, content_type: str) -> bool:
    return name.endswith(".pptx") or "presentationml" in content_type


def _extract_pdf(data: bytes) -> ExtractedMaterial:
    try:
        from pypdf import PdfReader
    except ImportError:
        return ExtractedMaterial(text="", status="unsupported", error="pypdf is not installed")

    reader = PdfReader(io.BytesIO(data))
    pages = reader.pages[:MAX_PAGES_PER_DOCUMENT]
    chunks: list[str] = []
    for page in pages:
        try:
            text = page.extract_text() or ""
        except Exception as exc:  # pragma: no cover - depends on malformed PDFs
            logger.warning("PDF page extraction failed: %s", exc)
            text = ""
        if text.strip():
            chunks.append(text.strip())
    text = "\n\n".join(chunks)
    return ExtractedMaterial(
        text=text,
        status="loaded" if text else "empty",
        pages=len(reader.pages),
        error=None if text else "No selectable text found in the PDF",
    )


def _extract_docx(data: bytes) -> ExtractedMaterial:
    try:
        from docx import Document
    except ImportError:
        return ExtractedMaterial(text="", status="unsupported", error="python-docx is not installed")

    document = Document(io.BytesIO(data))
    parts = [p.text.strip() for p in document.paragraphs if p.text and p.text.strip()]
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text and cell.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    text = "\n".join(parts)
    return ExtractedMaterial(
        text=text,
        status="loaded" if text else "empty",
        error=None if text else "No text found in the DOCX",
    )


def _extract_pptx(data: bytes) -> ExtractedMaterial:
    try:
        from pptx import Presentation
    except ImportError:
        return ExtractedMaterial(text="", status="unsupported", error="python-pptx is not installed")

    presentation = Presentation(io.BytesIO(data))
    chunks: list[str] = []
    for slide_number, slide in enumerate(presentation.slides, start=1):
        slide_parts = [f"Slide {slide_number}"]
        for shape in slide.shapes:
            text = getattr(shape, "text", "") or ""
            if text.strip():
                slide_parts.append(text.strip())
        if len(slide_parts) > 1:
            chunks.append("\n".join(slide_parts))
    text = "\n\n".join(chunks)
    return ExtractedMaterial(
        text=text,
        status="loaded" if text else "empty",
        pages=len(presentation.slides),
        error=None if text else "No text found in the PPTX",
    )


def extract_material(
    *,
    filename: str | None,
    content_type: str | None,
    data: bytes,
) -> ExtractedMaterial:
    name = (filename or "").lower()
    ctype = (content_type or "").lower()

    try:
        if _is_pdf(name, ctype):
            return _extract_pdf(data)
        if _is_docx(name, ctype):
            return _extract_docx(data)
        if _is_pptx(name, ctype):
            return _extract_pptx(data)

        # Plain text / markdown and similar formats.
        if any(name.endswith(ext) for ext in (".txt", ".md", ".markdown", ".csv", ".json")) or ctype.startswith(
            "text/"
        ):
            text = data.decode("utf-8", errors="ignore").strip()
            return ExtractedMaterial(
                text=text,
                status="loaded" if text else "empty",
                error=None if text else "File is empty",
            )
    except Exception as exc:
        logger.warning("Material extraction failed for %s: %s", filename, exc)
        return ExtractedMaterial(text="", status="error", error=str(exc)[:300])

    return ExtractedMaterial(
        text="",
        status="unsupported",
        error="Unsupported file type. Upload a PDF, DOCX, PPTX, or text file.",
    )

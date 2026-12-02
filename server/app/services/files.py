from __future__ import annotations

import io

from app.core.config import settings
from app.core.exceptions import ValidationError


async def read_upload_limited(upload, max_mb: int | None = None) -> bytes:
    limit = (max_mb or settings.max_upload_size_mb) * 1024 * 1024
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise ValidationError(
                f"File exceeds the {max_mb or settings.max_upload_size_mb} MB limit",
                code="file_too_large",
            )
        chunks.append(chunk)
    if total == 0:
        raise ValidationError("Uploaded file is empty")
    return b"".join(chunks)


def pdf_to_images(data: bytes) -> list[bytes]:
    import pypdfium2 as pdfium

    try:
        pdf = pdfium.PdfDocument(io.BytesIO(data))
    except Exception as exc:  # noqa: BLE001
        raise ValidationError("Invalid PDF document", details={"reason": str(exc)}) from exc
    if len(pdf) > settings.max_pdf_pages:
        raise ValidationError(
            f"PDF has too many pages (max {settings.max_pdf_pages})", code="pdf_too_many_pages"
        )
    results: list[bytes] = []
    for index in range(len(pdf)):
        page = pdf[index]
        bitmap = page.render(scale=2.0)
        image = bitmap.to_pil().convert("RGB")
        buffer = io.BytesIO()
        image.save(buffer, format="PNG", optimize=True)
        results.append(buffer.getvalue())
    return results


def validate_audio_bytes(data: bytes, content_type: str | None) -> str:
    if len(data) < 16:
        raise ValidationError("Audio file is too small")
    signatures = {
        b"RIFF": "audio/wav",
        b"ID3": "audio/mpeg",
        b"\xff\xfb": "audio/mpeg",
        b"\xff\xf3": "audio/mpeg",
        b"OggS": "audio/ogg",
        b"ftyp": "audio/mp4",
    }
    detected = None
    for signature, mime in signatures.items():
        offset = 4 if signature == b"ftyp" else 0
        if data[offset : offset + len(signature)] == signature:
            detected = mime
            break
    if detected is None:
        raise ValidationError("Unsupported or invalid audio signature")
    allowed = {
        "audio/wav",
        "audio/x-wav",
        "audio/mpeg",
        "audio/mp4",
        "audio/aac",
        "audio/ogg",
        "audio/x-m4a",
    }
    declared = (content_type or "").split(";")[0].strip()
    if declared and declared not in allowed and declared != "application/octet-stream":
        raise ValidationError("Unsupported audio content type")
    return detected

"""Sikkerhedskontrol af uploadede `.xlsx`-filer før openpyxl (06 Gate E; F9-06).

Kontrolleres på de rå bytes, så openpyxl aldrig ser en farlig fil:
- størrelse (413), ZIP-signatur og gyldig OOXML-pakke (415);
- makroer (`vbaProject.bin`, macro-enabled content types) (415);
- ZIP-bombe: samlet udpakket størrelse, kompressionsforhold og antal poster (422).
"""

import io
import zipfile
from dataclasses import dataclass

from app.domain.errors import (
    PayloadTooLargeError,
    RequestValidationFailedError,
    UnsupportedMediaTypeError,
)

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
# Browsere sender ofte octet-stream for .xlsx; indholdet kontrolleres under alle omstændigheder.
ACCEPTED_MEDIA_TYPES = frozenset({XLSX_MEDIA_TYPE, "application/octet-stream", ""})
_ZIP_SIGNATURE = b"PK\x03\x04"
_MAX_ENTRIES = 1_000


@dataclass(frozen=True, slots=True)
class UploadLimits:
    max_bytes: int
    max_uncompressed_bytes: int
    max_compression_ratio: int


def check_upload(filename: str, media_type: str | None, data: bytes, limits: UploadLimits) -> None:
    if len(data) > limits.max_bytes:
        raise PayloadTooLargeError()
    if not filename.lower().endswith(".xlsx"):
        raise UnsupportedMediaTypeError("Only .xlsx files are supported")
    if (media_type or "").split(";")[0].strip().lower() not in ACCEPTED_MEDIA_TYPES:
        raise UnsupportedMediaTypeError("Only .xlsx files are supported")
    if not data.startswith(_ZIP_SIGNATURE):
        raise UnsupportedMediaTypeError("The file is not a valid .xlsx workbook")
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise UnsupportedMediaTypeError("The file is not a valid .xlsx workbook") from exc
    with archive:
        entries = archive.infolist()
        names = {entry.filename.lower() for entry in entries}
        if "[content_types].xml" not in names or "xl/workbook.xml" not in names:
            raise UnsupportedMediaTypeError("The file is not a valid .xlsx workbook")
        if any(name.endswith("vbaproject.bin") or name.endswith(".bin") for name in names):
            raise UnsupportedMediaTypeError("Workbooks with macros are not allowed")
        if len(entries) > _MAX_ENTRIES:
            raise _zip_bomb()
        total = sum(entry.file_size for entry in entries)
        compressed = sum(entry.compress_size for entry in entries) or 1
        if (
            total > limits.max_uncompressed_bytes
            or total / compressed > limits.max_compression_ratio
        ):
            raise _zip_bomb()
        content_types = archive.read("[Content_Types].xml").lower()
        if b"macroenabled" in content_types or b"vbaproject" in content_types:
            raise UnsupportedMediaTypeError("Workbooks with macros are not allowed")


def _zip_bomb() -> RequestValidationFailedError:
    return RequestValidationFailedError(
        "file", "The workbook expands to an unsafe size and was rejected"
    )

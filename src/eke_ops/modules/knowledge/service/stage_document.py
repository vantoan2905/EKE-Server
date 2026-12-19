from hashlib import sha256
from pathlib import Path
from typing import BinaryIO

from eke_ops.modules.ocr.service.markdown_service import MEDIA_TYPES
from eke_ops.modules.ocr.service.upload import Upload

from .document_input import DocumentInput


def stage_document(source: BinaryIO, filename: str | None) -> DocumentInput:
    with Upload().stage(source, allow_pdf=True) as path:
        data = path.read_bytes()
        name = Path((filename or "document").replace("\\", "/")).name[:255] or "document"
        return DocumentInput(name, MEDIA_TYPES[path.suffix], data, sha256(data).hexdigest())

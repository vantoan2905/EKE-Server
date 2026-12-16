from .document_chunk import DocumentChunk
from .document_summary import DocumentSummary


class DocumentResponse(DocumentSummary):
    chunks: list[DocumentChunk]

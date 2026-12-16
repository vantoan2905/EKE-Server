"""Typed data exchanged between document access and authorization layers."""

from .document_access import DocumentAccess
from .document_chunk import DocumentChunk
from .document_response import DocumentResponse
from .document_summary import DocumentSummary

__all__ = ["DocumentAccess", "DocumentSummary", "DocumentChunk", "DocumentResponse"]

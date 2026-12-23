"""Embedding providers. Build one from settings with `create_embedder`."""

from .factory import create_embedder
from .hashing import HashingEmbedder

__all__ = ["HashingEmbedder", "create_embedder"]

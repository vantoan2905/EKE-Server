from collections.abc import Sequence
from functools import cached_property

DEFAULT_MODEL = "BAAI/bge-small-en-v1.5"


class FastEmbedEmbedder:
    """Local ONNX embeddings through fastembed; text never leaves the server.

    Install with `uv sync --extra embeddings`. The model downloads on first use
    and is cached in `cache_dir` (FASTEMBED_CACHE_PATH by default).
    """

    def __init__(self, model: str = DEFAULT_MODEL, cache_dir: str | None = None) -> None:
        self.model_name = model or DEFAULT_MODEL
        self.cache_dir = cache_dir or None
        self.name = f"fastembed:{self.model_name}"

    @cached_property
    def model(self):
        try:
            from fastembed import TextEmbedding
        except ImportError as exc:
            raise RuntimeError(
                "fastembed is not installed; run `uv sync --extra embeddings`"
            ) from exc
        return TextEmbedding(self.model_name, cache_dir=self.cache_dir)

    @cached_property
    def dimension(self) -> int:
        return len(self.embed_query("dimension probe"))

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [vector.tolist() for vector in self.model.passage_embed(list(texts))]

    def embed_query(self, text: str) -> list[float]:
        return next(iter(self.model.query_embed(text))).tolist()

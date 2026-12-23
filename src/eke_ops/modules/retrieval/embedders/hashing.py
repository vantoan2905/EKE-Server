import hashlib
import math
from collections.abc import Sequence

from eke_ops.modules.retrieval.text import content_words


class HashingEmbedder:
    """Deterministic feature-hashing vectors over words and character trigrams.

    It needs no model download, so tests and offline demos can exercise the dense
    pipeline. It captures word overlap and spelling variants, not meaning: use a
    neural embedder to measure semantic retrieval.
    """

    def __init__(self, dimension: int = 512) -> None:
        self.dimension = dimension
        self.name = f"hashing-v1-{dimension}"

    def _features(self, text: str) -> list[str]:
        features = []
        for word in content_words(text):
            features.append(f"w:{word}")
            padded = f"<{word}>"
            features.extend(f"c:{padded[i : i + 3]}" for i in range(len(padded) - 2))
        return features

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for feature in self._features(text):
            digest = hashlib.blake2b(feature.encode(), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "little") % self.dimension
            vector[index] += 1.0 if digest[4] & 1 else -1.0
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)

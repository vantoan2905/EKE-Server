from eke_ops.modules.retrieval.ports import Embedder

from .hashing import HashingEmbedder


def create_embedder(provider: str, model: str = "", **options: str) -> Embedder:
    """Build the configured embedder: fastembed (local), openai or hashing."""
    if provider == "fastembed":
        from .fastembed_embedder import FastEmbedEmbedder

        return FastEmbedEmbedder(model, options.get("cache_dir"))
    if provider == "openai":
        from .openai_embedder import OpenAIEmbedder

        return OpenAIEmbedder(options.get("api_key", ""), model)
    if provider == "hashing":
        return HashingEmbedder(int(model) if model else 512)
    raise ValueError("EMBEDDING_PROVIDER must be fastembed, openai or hashing")

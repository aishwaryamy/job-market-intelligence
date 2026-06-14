"""
Embedding utility for semantic search.

We use a simple approach compatible with pgvector:
generate text embeddings from job postings and resumes
so we can find semantically similar content.

We use the `sentence-transformers` library with a lightweight model
(all-MiniLM-L6-v2, 384 dimensions) to avoid needing an OpenAI key.
The pgvector column dimension is set to 384 for this model.

To swap to OpenAI text-embedding-3-small (1536 dims), just change the
generate_embedding function and update EMBEDDING_DIM in config.py.
"""
import logging
from typing import Optional
from functools import lru_cache

logger = logging.getLogger(__name__)

EMBEDDING_DIM = 384  # all-MiniLM-L6-v2 output dimension


@lru_cache(maxsize=1)
def _get_model():
    """Load embedding model once and cache it."""
    try:
        from sentence_transformers import SentenceTransformer
        model = SentenceTransformer("all-MiniLM-L6-v2")
        logger.info("Loaded embedding model: all-MiniLM-L6-v2")
        return model
    except ImportError:
        logger.warning("sentence-transformers not installed — embeddings disabled")
        return None


def generate_embedding(text: str) -> Optional[list[float]]:
    """
    Generate a normalized embedding vector for a text string.
    Returns None if the embedding model isn't available.
    """
    model = _get_model()
    if model is None:
        return None
    try:
        embedding = model.encode(text, normalize_embeddings=True)
        return embedding.tolist()
    except Exception as e:
        logger.error(f"Embedding generation error: {e}")
        return None


def generate_embeddings_batch(texts: list[str]) -> list[Optional[list[float]]]:
    """Generate embeddings for a batch of texts efficiently."""
    model = _get_model()
    if model is None:
        return [None] * len(texts)
    try:
        embeddings = model.encode(texts, normalize_embeddings=True, batch_size=32)
        return [e.tolist() for e in embeddings]
    except Exception as e:
        logger.error(f"Batch embedding error: {e}")
        return [None] * len(texts)

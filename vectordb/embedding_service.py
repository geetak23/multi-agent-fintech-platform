import hashlib
from typing import List

from config.settings import settings
from utils.logger import get_logger


class EmbeddingService:
    """
    Embedding provider with a deterministic fallback for local development.
    """

    def __init__(self, model_name: str | None = None):
        self.model_name = model_name or settings.embedding_model
        self.embedding_model = None
        self.logger = get_logger("embedding_service")

    def embed(self, text: str) -> List[float]:
        if not settings.use_sentence_transformers:
            return self._fallback_embedding(text)

        if self.embedding_model is None:
            try:
                from sentence_transformers import SentenceTransformer

                self.embedding_model = SentenceTransformer(self.model_name)
            except Exception as exc:
                self.logger.warning("SentenceTransformer unavailable, using fallback embeddings: %s", exc)
                return self._fallback_embedding(text)

        return self.embedding_model.encode(text).tolist()

    def _fallback_embedding(self, text: str, dimensions: int = 384) -> List[float]:
        values = []
        seed = text.encode("utf-8")
        counter = 0

        while len(values) < dimensions:
            digest = hashlib.blake2b(seed + str(counter).encode("utf-8"), digest_size=32).digest()
            values.extend(byte / 255.0 for byte in digest)
            counter += 1

        return values[:dimensions]

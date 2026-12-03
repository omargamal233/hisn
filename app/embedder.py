"""embed(texts) -> vectors using BGE-M3 (local). Day 1-2."""
from sentence_transformers import SentenceTransformer
from app.config import EMBEDDING_MODEL_PATH

_model = SentenceTransformer(EMBEDDING_MODEL_PATH)  
_model.max_seq_length = 512

def embed(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    return _model.encode(texts, batch_size=16, normalize_embeddings=True).tolist()
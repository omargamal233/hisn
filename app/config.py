"""Settings loaded from .env (DB url, LLM key, JWT secret, embedding model name)."""
import os

from dotenv import load_dotenv

load_dotenv()

EMBEDDING_MODEL_PATH = os.getenv(
    "EMBEDDING_MODEL_PATH",
    "D:/GenAi/Final project/EmbeddingModel_BGE-M3",
)

DATABASE_URL = os.getenv("DATABASE_URL")
DATABASE_USER = os.getenv("POSTGRES_USER")
DATABASE_PASSWORD = os.getenv("POSTGRES_PASSWORD")
DATABASE_NAME = os.getenv("POSTGRES_DB")


EMBEDDING_DIM = 1024

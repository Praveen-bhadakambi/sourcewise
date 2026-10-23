"""Central settings. Values come from environment variables or backend/.env."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://sourcewise:sourcewise@localhost:5433/sourcewise"

    # Embedding model. The dimension MUST match vector(384) in schema.sql.
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dim: int = 384

    # Chunking (measured in words, a rough stand-in for tokens).
    chunk_words: int = 180
    chunk_overlap_words: int = 30

    # Uploads
    max_upload_mb: int = 10
    allowed_extensions: tuple[str, ...] = (".pdf", ".md", ".txt")


settings = Settings()

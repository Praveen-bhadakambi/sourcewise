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

    # Retrieval
    top_k: int = 5                    # passages sent to the LLM
    candidates_per_method: int = 20   # candidates taken from vector search and from keyword search
    # Minimum cosine similarity of the best passage. Below this we answer "not found"
    # without calling the LLM. Tune it on your own documents.
    min_similarity: float = 0.30

    # LLM (Groq). Leave the key empty in code; put it in backend/.env only.
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-20b"        # check Groq's current model list
    groq_base_url: str = "https://api.groq.com/openai/v1"
    llm_timeout_seconds: int = 30
    llm_max_tokens: int = 1500

    # Authentication (Day 3). JWT_SECRET must be set in backend/.env, at least 32 characters.
    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60


settings = Settings()

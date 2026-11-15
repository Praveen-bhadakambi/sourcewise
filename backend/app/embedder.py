"""Turn text into vectors with a local SentenceTransformers model."""
from app.config import settings

_model = None


def get_model():
    """Load the model once. The first run downloads it, so it needs internet."""
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer

        _model = SentenceTransformer(settings.embedding_model)

        # Newer versions renamed this method; fall back to the old name for older versions.
        dim_fn = getattr(_model, "get_embedding_dimension", None) or _model.get_sentence_embedding_dimension
        dim = dim_fn()
        if dim != settings.embedding_dim:
            raise RuntimeError(
                f"Model outputs {dim}-dimensional vectors but EMBEDDING_DIM={settings.embedding_dim}. "
                "Update EMBEDDING_DIM and the vector(...) size in schema.sql to match."
            )
    return _model


def embed_texts(texts: list[str]) -> list[list[float]]:
    vectors = get_model().encode(
        texts, batch_size=32, normalize_embeddings=True, show_progress_bar=False
    )
    return [v.tolist() for v in vectors]


def to_pgvector(vector: list[float]) -> str:
    """Format a vector as pgvector's text form, e.g. '[0.1,0.2,0.3]'."""
    return "[" + ",".join(f"{x:.6f}" for x in vector) + "]"
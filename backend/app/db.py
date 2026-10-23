"""Database connection helper (psycopg 3)."""
from contextlib import contextmanager

import psycopg

from app.config import settings


@contextmanager
def get_conn():
    """Open a connection. Commits on success, rolls back on error, always closes."""
    with psycopg.connect(settings.database_url) as conn:
        yield conn


def pgvector_installed() -> bool:
    """True if the database is reachable AND the pgvector extension is enabled."""
    with get_conn() as conn:
        row = conn.execute("SELECT 1 FROM pg_extension WHERE extname = 'vector'").fetchone()
        return row is not None

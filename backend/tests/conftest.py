"""Shared test setup.

The database tests use a separate, throwaway database called `sourcewise_test`. It is created
from schema.sql at the start of the test run and dropped at the end, so your real data is
never touched. If PostgreSQL is not running, those tests are SKIPPED (start it with
`docker compose up -d`).
"""
import hashlib
import math
import re
import urllib.parse
from pathlib import Path

import psycopg
import pytest

from app.config import settings

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schema.sql"
TEST_DB_NAME = "sourcewise_test"


def _with_database(url: str, name: str) -> str:
    parts = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit(parts._replace(path="/" + name))


# ---------- stand-in embedder: no model download, fast and repeatable ----------

_STOP = {"the", "and", "for", "are", "was", "what", "how", "does", "with", "that", "this", "from",
         "you", "can", "of", "to", "in", "a", "is", "on", "do", "be", "it", "at", "my", "we", "by",
         "or", "an", "as"}


def fake_embed(texts):
    """Hashed bag-of-words vectors (384 numbers). Similar wording gives similar vectors."""
    out = []
    for text in texts:
        vec = [0.0] * 384
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            if word in _STOP or len(word) < 3:
                continue
            vec[int(hashlib.md5(word.encode()).hexdigest(), 16) % 384] += 1.0
        norm = math.sqrt(sum(x * x for x in vec)) or 1.0
        out.append([x / norm for x in vec])
    return out


@pytest.fixture(autouse=True)
def _test_settings(monkeypatch):
    monkeypatch.setattr(settings, "jwt_secret", "test-secret-" + "x" * 40)
    import app.ingestion
    import app.retrieval
    monkeypatch.setattr(app.ingestion, "embed_texts", fake_embed)
    monkeypatch.setattr(app.retrieval, "embed_texts", fake_embed)


# ---------- throwaway database ----------

@pytest.fixture(scope="session")
def test_database():
    dev_url = settings.database_url
    try:
        admin = psycopg.connect(_with_database(dev_url, "postgres"), autocommit=True, connect_timeout=5)
    except psycopg.OperationalError as exc:
        pytest.skip(f"PostgreSQL is not reachable ({type(exc).__name__}). Run `docker compose up -d` first.")

    with admin:
        admin.execute(f"DROP DATABASE IF EXISTS {TEST_DB_NAME} WITH (FORCE)")
        admin.execute(f"CREATE DATABASE {TEST_DB_NAME}")
        test_url = _with_database(dev_url, TEST_DB_NAME)
        with psycopg.connect(test_url, autocommit=True) as conn:
            conn.execute(SCHEMA_PATH.read_text(encoding="utf-8"))

        settings.database_url = test_url
        try:
            yield test_url
        finally:
            settings.database_url = dev_url
            admin.execute(f"DROP DATABASE IF EXISTS {TEST_DB_NAME} WITH (FORCE)")


# ---------- a small company: documents with different owners and access levels ----------

# (title, department, access_level, text)
DOCUMENTS = [
    ("hr_leave", "hr", "department",
     "Full-time employees receive 20 days of paid annual leave per calendar year. "
     "Leave requests are submitted through the HR portal."),
    ("eng_laptop", "engineering", "department",
     "A lost or stolen laptop must be reported to the security team within 24 hours. "
     "Use the approved VPN for remote access to internal systems."),
    ("finance_expenses", "finance", "department",
     "Expense reports must be submitted within 15 working days with all receipts attached."),
    ("hr_layoff_plan", "hr", "admin",
     "CONFIDENTIAL restructuring plan: the layoff list for next quarter is prepared by the "
     "executive team and must not be shared with employees."),
    ("finance_budget", "finance", "admin",
     "CONFIDENTIAL board budget: executive compensation bands and acquisition targets are "
     "reviewed in the closed session."),
    ("public_visitors", "general", "public",
     "Visitors must sign in at reception and wear a visitor badge at all times in the office."),
]


@pytest.fixture(scope="session")
def corpus(test_database):
    """Loads the documents above. Returns {title: (department, access_level)}."""
    import app.ingestion as ingestion

    patch = pytest.MonkeyPatch()
    patch.setattr(ingestion, "embed_texts", fake_embed)
    try:
        for title, department, access_level, text in DOCUMENTS:
            result = ingestion.ingest_document(
                filename=f"{title}.txt", data=text.encode(), department=department,
                access_level=access_level, title=title,
            )
            assert result["status"] == "ready", result
    finally:
        patch.undo()
    return {title: (department, access_level) for title, department, access_level, _ in DOCUMENTS}

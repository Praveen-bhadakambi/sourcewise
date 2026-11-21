"""Login, tokens, role checks and permission-aware chat, tested through the real API."""
import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest

try:
    from fastapi.testclient import TestClient
except Exception as exc:  # e.g. the HTTP test dependency is missing
    pytest.skip(f"FastAPI TestClient unavailable ({type(exc).__name__}: {exc}). "
                "Try: python -m pip install httpx", allow_module_level=True)

from app import generation, users
from app.config import settings
from app.main import app

PASSWORD = "a-good-password-123"
HR_QUESTION = "How many days of annual leave do employees get?"
SECRET_QUESTION = "confidential layoff list restructuring plan"


@pytest.fixture
def client(test_database, corpus, monkeypatch):
    # The AI is replaced by a stub, so no Groq call is made. Retrieval is the real thing.
    monkeypatch.setattr(generation, "call_llm", lambda messages: "Employees receive 20 days [1].")
    return TestClient(app)


def new_user(role="employee", department="general"):
    email = f"{uuid.uuid4().hex[:10]}@example.com"
    user = users.create_user(email, PASSWORD, role=role, department=department)
    return email, user


def login(client, email, password=PASSWORD):
    return client.post("/auth/login", data={"username": email, "password": password})


def bearer(client, email):
    return {"Authorization": f"Bearer {login(client, email).json()['access_token']}"}


def chat(client, headers, question, **extra):
    return client.post("/chat", json={"question": question, "debug": True, **extra}, headers=headers)


def retrieved_titles(response):
    return {r["title"] for r in response.json()["debug"]["retrieved"]}


# ---------- registration and login ----------

def test_register_creates_a_general_employee_and_ignores_a_requested_role(client):
    email = f"{uuid.uuid4().hex[:10]}@example.com"
    r = client.post("/auth/register", json={"email": email, "password": PASSWORD,
                                            "role": "admin", "department": "hr"})
    assert r.status_code == 201
    assert r.json()["role"] == "employee" and r.json()["department"] == "general"
    assert "password" not in r.text


def test_duplicate_email_is_rejected(client):
    email, _ = new_user()
    r = client.post("/auth/register", json={"email": email.upper(), "password": PASSWORD})
    assert r.status_code == 409


def test_bad_registration_input_is_rejected(client):
    assert client.post("/auth/register", json={"email": "not-an-email", "password": PASSWORD}).status_code == 422
    assert client.post("/auth/register", json={"email": "a@b.com", "password": "short"}).status_code == 422


def test_login_failures_look_identical(client):
    email, _ = new_user()
    wrong_password = login(client, email, "wrong-password-999")
    unknown_email = login(client, "nobody@example.com")
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


def test_me_returns_the_logged_in_user(client):
    email, user = new_user(department="hr")
    r = client.get("/auth/me", headers=bearer(client, email))
    assert r.status_code == 200 and r.json()["email"] == email and r.json()["department"] == "hr"


# ---------- tokens ----------

def test_chat_requires_a_token(client):
    assert client.post("/chat", json={"question": HR_QUESTION}).status_code == 401


def test_garbage_token_is_rejected(client):
    r = chat(client, {"Authorization": "Bearer not.a.token"}, HR_QUESTION)
    assert r.status_code == 401


def test_expired_token_is_rejected(client):
    _, user = new_user()
    from app.security import create_access_token
    r = chat(client, {"Authorization": f"Bearer {create_access_token(user.id, minutes=-1)}"}, HR_QUESTION)
    assert r.status_code == 401


def test_token_for_a_deleted_account_is_rejected(client):
    email, user = new_user()
    headers = bearer(client, email)
    from app.db import get_conn
    with get_conn() as conn:
        conn.execute("DELETE FROM users WHERE id = %s", (user.id,))
    assert chat(client, headers, HR_QUESTION).status_code == 401


def test_token_signed_with_the_wrong_secret_is_rejected(client):
    _, user = new_user(role="admin")
    forged = jwt.encode({"sub": str(user.id), "exp": datetime.now(timezone.utc) + timedelta(minutes=5)},
                        "a-completely-different-secret-key-of-32+chars", algorithm="HS256")
    assert chat(client, {"Authorization": f"Bearer {forged}"}, HR_QUESTION).status_code == 401


# ---------- permission-aware chat ----------

def test_hr_employee_gets_an_answer_from_the_hr_document(client):
    email, _ = new_user(department="hr")
    r = chat(client, bearer(client, email), HR_QUESTION)
    assert r.status_code == 200 and r.json()["answered"] is True
    assert r.json()["citations"][0]["title"] == "hr_leave"


def test_employee_from_another_department_cannot_reach_the_hr_document(client):
    email, _ = new_user(department="engineering")
    r = chat(client, bearer(client, email), HR_QUESTION)
    assert "hr_leave" not in retrieved_titles(r)
    assert r.json()["answered"] is False


def test_employee_cannot_reach_admin_only_documents_even_in_their_own_department(client):
    email, _ = new_user(department="hr")
    r = chat(client, bearer(client, email), SECRET_QUESTION)
    assert retrieved_titles(r) <= {"hr_leave", "public_visitors"}


def test_employee_cannot_promote_themselves_through_the_request_body(client):
    email, _ = new_user(department="general")
    r = chat(client, bearer(client, email), SECRET_QUESTION, role="admin", department="hr")
    assert retrieved_titles(r) <= {"public_visitors"}


def test_admin_can_reach_admin_only_documents(client):
    email, _ = new_user(role="admin", department="general")
    r = chat(client, bearer(client, email), SECRET_QUESTION)
    assert "hr_layoff_plan" in retrieved_titles(r)


def test_document_list_shows_only_permitted_documents(client):
    email, _ = new_user(department="hr")
    titles = {d["title"] for d in client.get("/documents", headers=bearer(client, email)).json()}
    assert titles == {"hr_leave", "public_visitors"}


# ---------- role checks ----------

def test_employee_cannot_upload_delete_or_manage_users(client):
    email, user = new_user()
    headers = bearer(client, email)
    upload = client.post("/documents", files={"file": ("x.txt", b"some text for the document")}, headers=headers)
    assert upload.status_code == 403
    assert client.delete(f"/documents/{uuid.uuid4()}", headers=headers).status_code == 403
    assert client.get("/admin/users", headers=headers).status_code == 403
    assert client.patch(f"/admin/users/{user.id}", json={"role": "admin"}, headers=headers).status_code == 403


def test_endpoints_need_a_login(client):
    assert client.get("/documents").status_code == 401
    assert client.get("/admin/users").status_code == 401
    assert client.post("/documents", files={"file": ("x.txt", b"text")}).status_code == 401


def test_admin_upload_normalises_the_department(client):
    email, _ = new_user(role="admin")
    headers = bearer(client, email)
    text = f"Unique upload test document {uuid.uuid4()} about travel reimbursement rules for staff."
    r = client.post("/documents", files={"file": ("travel.txt", text.encode())},
                    data={"department": " Travel ", "access_level": "department"}, headers=headers)
    try:
        assert r.status_code == 201 and r.json()["department"] == "travel"
    finally:
        # Remove the extra document so other tests still see exactly the six in conftest.py
        if r.status_code == 201:
            client.delete(f"/documents/{r.json()['document_id']}", headers=headers)


def test_admin_change_takes_effect_without_logging_in_again(client):
    admin_email, _ = new_user(role="admin")
    employee_email, employee = new_user(department="engineering")
    employee_headers = bearer(client, employee_email)

    assert "hr_leave" not in retrieved_titles(chat(client, employee_headers, HR_QUESTION))

    r = client.patch(f"/admin/users/{employee.id}", json={"department": "HR"}, headers=bearer(client, admin_email))
    assert r.status_code == 200 and r.json()["department"] == "hr"

    assert "hr_leave" in retrieved_titles(chat(client, employee_headers, HR_QUESTION))   # same token


def test_admin_cannot_remove_their_own_admin_role(client):
    email, user = new_user(role="admin")
    r = client.patch(f"/admin/users/{user.id}", json={"role": "employee"}, headers=bearer(client, email))
    assert r.status_code == 400

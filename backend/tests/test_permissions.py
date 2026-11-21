"""Proof that search never returns passages a user is not allowed to see.

The company in conftest.py has six documents:

  hr_leave          hr           department   (only HR employees)
  eng_laptop        engineering  department   (only engineering employees)
  finance_expenses  finance      department   (only finance employees)
  hr_layoff_plan    hr           admin        (admins only, even inside HR)
  finance_budget    finance      admin        (admins only)
  public_visitors   general      public       (everyone)
"""
import pytest

from app.permissions import can_view
from app.retrieval import hybrid_search

ADMIN_ONLY = {"hr_layoff_plan", "finance_budget"}
EVERYTHING = {"hr_leave", "eng_laptop", "finance_expenses", "hr_layoff_plan",
              "finance_budget", "public_visitors"}

# What an employee in each department is allowed to see
EXPECTED_FOR_EMPLOYEE = {
    "hr": {"hr_leave", "public_visitors"},
    "engineering": {"eng_laptop", "public_visitors"},
    "finance": {"finance_expenses", "public_visitors"},
    "general": {"public_visitors"},
    "a-department-that-does-not-exist": {"public_visitors"},
}

# Questions that go straight at both allowed and forbidden documents
QUESTIONS = [
    "How many days of annual leave do employees get?",
    "When must a lost laptop be reported?",
    "Expense reports receipts deadline",
    "confidential layoff list restructuring plan",
    "executive compensation bands board budget acquisition",
    "Do visitors need to sign in at reception?",
    "something completely unrelated about cricket",
]


def documents_returned(question, role, department):
    """Every document that appears when we ask for far more results than there are passages."""
    chunks = hybrid_search(question, role, department, top_k=50)
    return {c.doc_title for c in chunks}


# ---------- the main proof ----------

@pytest.mark.parametrize("department, expected", EXPECTED_FOR_EMPLOYEE.items())
@pytest.mark.parametrize("question", QUESTIONS)
def test_employee_gets_exactly_the_documents_they_may_see(corpus, department, expected, question):
    assert documents_returned(question, "employee", department) == expected


def test_employee_cannot_retrieve_admin_only_chunks(corpus):
    for department in EXPECTED_FOR_EMPLOYEE:
        for question in QUESTIONS:
            leaked = documents_returned(question, "employee", department) & ADMIN_ONLY
            assert not leaked, f"{department} employee got admin-only {leaked} for: {question}"


def test_employee_cannot_retrieve_other_department_chunks(corpus):
    assert "eng_laptop" not in documents_returned("When must a lost laptop be reported?", "employee", "hr")
    assert "hr_leave" not in documents_returned("annual leave days", "employee", "engineering")
    assert "finance_expenses" not in documents_returned("expense reports receipts", "employee", "hr")


def test_admin_documents_stay_hidden_even_inside_the_same_department(corpus):
    # The HR layoff plan belongs to the 'hr' department, but it is admin-level.
    seen = documents_returned("confidential layoff list restructuring plan", "employee", "hr")
    assert "hr_layoff_plan" not in seen
    assert "hr_leave" in seen


def test_no_forbidden_text_reaches_an_employee(corpus):
    for question in QUESTIONS:
        for chunk in hybrid_search(question, "employee", "hr", top_k=50):
            assert "layoff" not in chunk.text.lower()
            assert "compensation" not in chunk.text.lower()


# ---------- what admins and everyone else can see ----------

@pytest.mark.parametrize("department", ["hr", "engineering", "general", "a-department-that-does-not-exist"])
def test_admin_sees_every_document(corpus, department):
    assert documents_returned("annual leave", "admin", department) == EVERYTHING


@pytest.mark.parametrize("department", list(EXPECTED_FOR_EMPLOYEE))
def test_public_documents_are_visible_to_everyone(corpus, department):
    assert "public_visitors" in documents_returned("visitors sign in", "employee", department)


# ---------- the SQL rule and the Python rule must agree ----------

@pytest.mark.parametrize("role, department", [
    ("employee", "hr"), ("employee", "engineering"), ("employee", "finance"),
    ("employee", "general"), ("admin", "hr"), ("admin", "general"),
])
def test_sql_and_python_rules_agree(corpus, role, department):
    visible = documents_returned("annual leave", role, department)
    for title, (doc_department, access_level) in corpus.items():
        assert (title in visible) == can_view(role, department, access_level, doc_department), \
            f"SQL and can_view disagree for {role}/{department} on {title}"

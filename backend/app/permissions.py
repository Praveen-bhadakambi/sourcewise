"""One place that defines who may see which document.

The SQL fragment is used inside the search query (so forbidden passages are never even
ranked) and inside the document list. `can_view` is the same rule in plain Python; a test
checks that the two always agree.
"""

# Uses the query parameters %(dept)s (the user's department) and %(is_admin)s (true/false).
VISIBLE_DOCUMENTS_SQL = """(
            d.access_level = 'public'
         OR (d.access_level = 'department' AND d.department = %(dept)s)
         OR %(is_admin)s
      )"""


def visibility_params(role: str, department: str) -> dict:
    return {"dept": department, "is_admin": role == "admin"}


def can_view(role: str, department: str, access_level: str, doc_department: str) -> bool:
    if role == "admin":
        return True                      # admins see everything
    if access_level == "public":
        return True                      # everyone, including other departments
    if access_level == "department":
        return doc_department == department
    return False                         # 'admin' documents are for admins only

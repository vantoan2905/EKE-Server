import pytest

from eke_ops.modules.identity.policy import (
    AuthorizationDenied,
    Principal,
    authorize,
    check_authorization,
)


def principal(user: str, organization: str, departments: set[str]) -> Principal:
    return Principal(user, organization, "Employee", frozenset(departments), frozenset({"atlas"}))


def resource(organization: str, departments: list[str], classification: str = "internal") -> dict:
    return {
        "organization_id": organization,
        "workspace_organization_id": organization,
        "departments": departments,
        "projects": ["atlas"],
        "classification": classification,
    }


def test_atlas_department_and_tenant_isolation() -> None:
    engineer = principal("user-eng", "org-northstar", {"engineering"})
    finance = principal("user-fin", "org-northstar", {"finance"})
    other = principal("user-other", "org-harbor", {"research"})

    engineering_doc = resource("org-northstar", ["engineering"])
    finance_doc = resource("org-northstar", ["finance"], "confidential")
    assert check_authorization(engineer, "document:read", engineering_doc)[0]
    assert not check_authorization(engineer, "document:read", finance_doc)[0]
    assert check_authorization(finance, "document:read", finance_doc)[0]
    assert not check_authorization(other, "document:read", engineering_doc)[0]


def test_workspace_role_and_unknown_classification_fail_closed() -> None:
    engineer = principal("user-eng", "org-northstar", {"engineering"})
    doc = resource("org-northstar", ["engineering"])
    assert not check_authorization(engineer, "document:write", doc)[0]
    assert not check_authorization(
        engineer, "document:read", {**doc, "workspace_organization_id": "org-harbor"}
    )[0]
    assert not check_authorization(engineer, "document:read", {**doc, "classification": "secret"})[
        0
    ]


def test_decorator_blocks_operation_before_it_runs_and_preserves_reason() -> None:
    engineer = principal("user-eng", "org-northstar", {"engineering"})
    calls = []

    @authorize("document:read")
    def read_document(user, document):
        calls.append(document)
        return "content"

    allowed_doc = resource("org-northstar", ["engineering"])
    denied_doc = resource("org-northstar", ["finance"])
    assert read_document(engineer, allowed_doc) == "content"
    with pytest.raises(AuthorizationDenied) as error:
        read_document(engineer, denied_doc)
    assert error.value.reason == "department_denied"
    assert calls == [allowed_doc]


def test_typed_document_scope_preserves_authorization_rules() -> None:
    from eke_ops.modules.identity.dto import DocumentScope
    from eke_ops.modules.knowledge.dto import DocumentAccess

    user = principal("user-eng", "org-northstar", {"engineering"})
    document = DocumentAccess.from_row(
        {
            "id": "doc",
            "title": "Budget",
            "version": 1,
            "organization_id": "org-northstar",
            "workspace_organization_id": "org-northstar",
            "classification": "confidential",
            "departments": ["finance"],
            "projects": ["atlas"],
        }
    )
    assert check_authorization(user, "document:read", document) == (False, "department_denied")
    scope = DocumentScope("org-northstar", "org-northstar")
    assert check_authorization(user, "document:read", scope) == (True, "allowed")

from contextlib import nullcontext
from unittest.mock import Mock

import pytest
from fastapi import HTTPException

from eke_ops.api.app import app
from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.knowledge import controller as api
from eke_ops.modules.knowledge import service


def test_document_read_denied_before_fetching_chunks():
    principal = Principal("u", "org", "Employee", frozenset({"engineering"}), frozenset({"p"}))
    document = {
        "id": "d",
        "title": "Test",
        "version": 1,
        "organization_id": "org",
        "workspace_organization_id": "org",
        "classification": "confidential",
        "departments": ["finance"],
        "projects": ["p"],
    }
    repo = Mock()
    from eke_ops.modules.knowledge.dto import DocumentAccess

    repo.get.return_value = DocumentAccess.from_row(document)
    audit = Mock()
    documents = service.DocumentService(lambda: nullcontext(repo), audit)

    with pytest.raises(HTTPException) as error:
        api.read_document("d", principal, documents)
    assert error.value.status_code == 404
    repo.get.assert_called_once_with("d")
    repo.chunks.assert_not_called()
    audit.assert_called_once_with(
        principal, "document:read", "document", "d", False, "department_denied"
    )


def test_openapi_exposes_document_routes():
    paths = app.openapi()["paths"]
    assert "/api/v1/documents" in paths
    assert "/api/v1/documents/{document_id}" in paths


def test_document_response_contract_omits_authorization_fields():
    from eke_ops.modules.knowledge.dto import DocumentAccess

    principal = Principal("u", "org", "Employee", frozenset(), frozenset())
    document = DocumentAccess("d", "Title", 1, "internal", "org", "org", (), ())
    summary = service.document_summary(principal, document)
    assert summary.model_dump() == {
        "id": "d",
        "title": "Title",
        "version": 1,
        "classification": "internal",
    }
    schema = app.openapi()
    assert "DocumentResponse" in schema["components"]["schemas"]


def test_versioned_openapi_keeps_public_and_private_routes():
    paths = app.openapi()["paths"]
    assert "/api/v1/health" in paths
    assert "/api/v1/auth/login" in paths
    assert "security" not in paths["/api/v1/auth/login"]["post"]
    assert "security" not in paths["/api/v1/health"]["get"]
    assert "security" in paths["/api/v1/documents"]["get"]
    assert "/documents" not in paths
    assert "/auth/login" not in paths

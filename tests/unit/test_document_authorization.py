from contextlib import nullcontext
from unittest.mock import Mock
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from eke_ops.api import app as api
from eke_ops.modules.identity.policy import Principal


def test_document_read_denied_before_fetching_chunks(monkeypatch):
    principal = Principal('u', 'org', 'Employee', frozenset({'engineering'}), frozenset({'p'}))
    document = {'id': 'd', 'title': 'Test', 'version': 1, 'organization_id': 'org', 'workspace_organization_id': 'org',
                'classification': 'confidential', 'departments': ['finance'], 'projects': ['p']}
    connection = Mock()
    connection.execute.return_value.first.return_value = (SimpleNamespace(**document), 'org')
    monkeypatch.setattr(api, 'Session', lambda engine: nullcontext(connection))
    audit = Mock()
    monkeypatch.setattr(api, 'record_decision', audit)

    with pytest.raises(HTTPException) as error:
        api.read_document('d', principal)
    assert error.value.status_code == 404
    assert connection.execute.call_count == 1
    audit.assert_called_once_with(principal, 'document:read', 'document', 'd', False, 'department_denied')


def test_openapi_exposes_document_routes():
    paths = api.app.openapi()['paths']
    assert '/documents' in paths
    assert '/documents/{document_id}' in paths


def test_document_response_contract_omits_authorization_fields():
    from eke_ops.modules.knowledge.dto import DocumentAccess

    principal = Principal('u', 'org', 'Employee', frozenset(), frozenset())
    document = DocumentAccess('d', 'Title', 1, 'internal', 'org', 'org', (), ())
    summary = api.document_summary(principal, document)
    assert summary.model_dump() == {'id': 'd', 'title': 'Title', 'version': 1, 'classification': 'internal'}
    schema = api.app.openapi()
    assert 'DocumentResponse' in schema['components']['schemas']

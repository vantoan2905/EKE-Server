from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from eke_ops.api.app import EkeApplication
from eke_ops.api.dependencies import get_experiment_service, get_identity_service
from eke_ops.core.config import Settings
from eke_ops.modules.experiments import ExperimentNotFound
from eke_ops.modules.experiments.run_record import RunRecord
from eke_ops.modules.identity.dto import AuthenticatedAccount
from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.users.service import IdentityService

EVALUATOR = Principal("eval", "org", "Evaluator", frozenset(), frozenset())
EMPLOYEE = Principal("emp", "org", "Employee", frozenset(), frozenset())


@pytest.fixture
def api():
    app = EkeApplication(Settings(env={"DATABASE_URL": "sqlite://"}))
    account = AuthenticatedAccount("account", "user@example.test", "User", "user")
    app.state.services.guard.verify = Mock(return_value=(account, "token-hash"))
    identity = Mock(spec=IdentityService)
    service = Mock()
    audit = Mock()
    app.state.services.audit.record_decision = audit
    app.dependency_overrides[get_identity_service] = lambda: identity
    app.dependency_overrides[get_experiment_service] = lambda: service
    with TestClient(app, headers={"Authorization": "Bearer test-token"}) as client:
        yield client, identity, service, audit


@pytest.mark.parametrize("prefix", ["/api/v1", ""])
def test_employees_cannot_run_experiments(api, prefix):
    client, identity, service, audit = api
    identity.resolve_principal.return_value = EMPLOYEE
    response = client.post(f"{prefix}/experiments/exp/runs", json={"configuration_id": "c"})
    assert response.status_code == 403
    service.start_run.assert_not_called()
    audit.assert_called_once_with(
        EMPLOYEE, "experiment:run", "experiment", None, False, "role_denied"
    )


def test_evaluator_starts_a_run(api):
    client, identity, service, _ = api
    identity.resolve_principal.return_value = EVALUATOR
    service.start_run.return_value = RunRecord(
        "run-1", "exp", "c", "succeeded", "retrieval-1", 1, metrics={"recall_at_k": 1.0}
    )
    response = client.post("/api/v1/experiments/exp/runs", json={"configuration_id": "c"})
    assert response.status_code == 201
    assert response.json()["metrics"] == {"recall_at_k": 1.0}
    assert "created_by_user_id" not in response.json()
    service.start_run.assert_called_once_with(EVALUATOR, "exp", "c", False)


def test_unknown_runs_are_not_found(api):
    client, identity, service, _ = api
    identity.resolve_principal.return_value = EVALUATOR
    service.get_run.side_effect = ExperimentNotFound()
    assert client.get("/api/v1/runs/missing").status_code == 404


def test_experiment_routes_are_documented(api):
    client, *_ = api
    paths = client.get("/openapi.json").json()["paths"]
    for path in (
        "/api/v1/experiments",
        "/api/v1/experiments/{experiment_id}/runs",
        "/api/v1/runs/{run_id}/results",
        "/api/v1/evaluation/datasets/{dataset_id}/validation",
    ):
        assert path in paths

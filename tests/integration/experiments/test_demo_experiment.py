"""Run the seeded Atlas experiment through the HTTP API against a test database.

Requires EKE_TEST_DATABASE_URL pointing at a migrated database loaded with
EKE-Infra/mock_data/seed.py.
"""

import os
from secrets import token_urlsafe
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from eke_ops.api.app import EkeApplication
from eke_ops.core.config import Settings

DATASET = "dataset-atlas-access"


@pytest.fixture
def api():
    database_url = os.getenv("EKE_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("set EKE_TEST_DATABASE_URL to a migrated test database")
    app = EkeApplication(
        Settings(
            env={
                "DATABASE_URL": database_url,
                "ENABLE_DEMO_AUTH": "true",
                "JWT_SECRET_KEY": token_urlsafe(48),
                "CHAT_DEFAULT_MODE": "extractive",
            }
        )
    )
    engine = app.state.services.engine
    with engine.connect() as connection:
        if not connection.execute(
            text("SELECT 1 FROM eke_dev.evaluation_datasets WHERE id=:id"), {"id": DATASET}
        ).first():
            pytest.skip("load the demo fixture into the test database")
    suffix = uuid4().hex
    password = token_urlsafe()
    emails = {user: f"{user}-{suffix}@example.test" for user in ("user-admin", "user-eng")}
    created: list[str] = []
    with TestClient(app) as client:
        headers = {}
        try:
            for user, email in emails.items():
                assert (
                    client.post(
                        "/api/v1/auth/register",
                        json={"email": email, "password": password, "display_name": "Eval"},
                    ).status_code
                    == 201
                )
                with engine.begin() as connection:
                    connection.execute(
                        text("UPDATE eke_dev.accounts SET user_id=:user WHERE email=:email"),
                        {"user": user, "email": email},
                    )
                login = client.post(
                    "/api/v1/auth/login", json={"email": email, "password": password}
                )
                headers[user] = {"Authorization": f"Bearer {login.json()['access_token']}"}
            yield client, headers, created
        finally:
            with engine.begin() as connection:
                params = {"ids": created}
                connection.execute(
                    text("DELETE FROM eke_dev.traces WHERE user_id = ANY(:users)"),
                    {"users": list(emails)},
                )
                connection.execute(
                    text(
                        "DELETE FROM eke_dev.audit_events WHERE resource_id = ANY(:ids) "
                        "OR resource_id IN (SELECT id FROM eke_dev.experiment_runs "
                        "WHERE experiment_id = ANY(:ids))"
                    ),
                    params,
                )
                connection.execute(
                    text(
                        "DELETE FROM eke_dev.experiment_results WHERE run_id IN "
                        "(SELECT id FROM eke_dev.experiment_runs WHERE experiment_id = ANY(:ids))"
                    ),
                    params,
                )
                for table in ("experiment_runs", "experiment_configurations"):
                    connection.execute(
                        text(f"DELETE FROM eke_dev.{table} WHERE experiment_id = ANY(:ids)"),
                        params,
                    )
                connection.execute(
                    text("DELETE FROM eke_dev.experiments WHERE id = ANY(:ids)"), params
                )
                connection.execute(
                    text("DELETE FROM eke_dev.accounts WHERE email = ANY(:emails)"),
                    {"emails": list(emails.values())},
                )


def test_keyword_experiment_respects_each_users_access(api):
    client, headers, created = api
    admin = headers["user-admin"]

    validation = client.get(f"/api/v1/evaluation/datasets/{DATASET}/validation", headers=admin)
    assert validation.status_code == 200
    assert validation.json()["valid"], validation.json()["issues"]
    assert validation.json()["checksum"].startswith("sha256:")

    response = client.post(
        "/api/v1/experiments",
        headers=admin,
        json={
            "name": "Integration keyword vs dense",
            "dataset_id": DATASET,
            "configurations": [
                {"id": "keyword", "retriever": "keyword", "top_k": 3},
                {"id": "dense", "retriever": "dense", "top_k": 3},
            ],
        },
    )
    assert response.status_code == 201
    experiment = response.json()
    created.append(experiment["id"])
    ids = {item["retriever"]: item["id"] for item in experiment["configurations"]}
    keyword, dense = ids["keyword"], ids["dense"]

    run = client.post(
        f"/api/v1/experiments/{experiment['id']}/runs",
        headers=admin,
        json={"configuration_id": keyword},
    )
    assert run.status_code == 201
    run = run.json()
    assert run["status"] == "succeeded", run["error"]
    assert run["metrics"]["cases"] == 8
    assert run["metrics"]["access_violations"] == 0
    assert run["metrics"]["abstention_accuracy"] == 1.0
    assert run["metrics"]["recall_at_k"] > 0.5
    assert run["configuration"]["retriever"] == "keyword"

    results = client.get(f"/api/v1/runs/{run['id']}/results", headers=admin).json()
    by_case = {item["case_id"]: item for item in results}
    assert len(by_case) == 8
    # The same question yields different readable evidence for each user.
    assert "chunk-atlas-budget-1" not in by_case["case-eng"]["retrieved_chunk_ids"]
    assert "chunk-atlas-release-1" not in by_case["case-fin"]["retrieved_chunk_ids"]
    assert by_case["case-other"]["retrieved_chunk_ids"] == []
    assert by_case["case-other"]["abstained"]

    failed = client.post(
        f"/api/v1/experiments/{experiment['id']}/runs",
        headers=admin,
        json={"configuration_id": dense},
    ).json()
    assert (failed["status"], failed["error"]) == ("failed", "retriever_unavailable:dense")

    runs = client.get(f"/api/v1/experiments/{experiment['id']}/runs", headers=admin).json()
    assert {item["id"] for item in runs} == {run["id"], failed["id"]}

    employee = headers["user-eng"]
    assert client.get(f"/api/v1/runs/{run['id']}", headers=employee).status_code == 403
    assert (
        client.post(
            f"/api/v1/experiments/{experiment['id']}/runs",
            headers=employee,
            json={"configuration_id": keyword},
        ).status_code
        == 403
    )


def test_background_runs_are_executed_by_the_worker_and_streamed(api):
    client, headers, created = api
    admin = headers["user-admin"]
    experiment = client.post(
        "/api/v1/experiments",
        headers=admin,
        json={
            "name": "Integration background",
            "dataset_id": DATASET,
            "configurations": [{"id": "keyword", "retriever": "keyword", "top_k": 3}],
        },
    ).json()
    created.append(experiment["id"])
    queued = client.post(
        f"/api/v1/experiments/{experiment['id']}/runs",
        headers=admin,
        json={"configuration_id": experiment["configurations"][0]["id"], "background": True},
    ).json()
    assert queued["status"] == "queued"

    experiments = client.app.state.services.experiments
    while experiments.process_next():
        pass
    run = client.get(f"/api/v1/runs/{queued['id']}", headers=admin).json()
    assert run["status"] == "succeeded", run["error"]
    assert run["metrics"]["access_violations"] == 0

    events = client.get(f"/api/v1/runs/{queued['id']}/events", headers=admin)
    assert events.headers["content-type"].startswith("text/event-stream")
    assert '"status": "succeeded"' in events.text


def test_traces_are_recorded_and_redacted_for_colleagues(api):
    client, headers, _ = api
    employee, admin = headers["user-eng"], headers["user-admin"]
    question = "When is the Atlas release?"
    search = client.post("/api/v1/search", headers=employee, json={"query": question})
    assert search.status_code == 200
    assert (
        client.post("/api/v1/agent/ask", headers=employee, json={"question": question}).status_code
        == 200
    )

    mine = client.get("/api/v1/traces", headers=employee).json()
    assert [trace["kind"] for trace in mine][:2] == ["agent", "search"]
    assert mine[0]["question"] == question and mine[0]["status"] == "ok"
    assert mine[0]["steps"] and mine[0]["cited_chunk_ids"]
    assert client.get("/api/v1/traces?scope=organization", headers=employee).status_code == 403

    everyone = client.get("/api/v1/traces?scope=organization", headers=admin).json()
    colleague = next(trace for trace in everyone if trace["id"] == mine[0]["id"])
    assert colleague["question"] == "[redacted]"
    assert all(step.get("query") in (None, "[redacted]") for step in colleague["steps"])

    summary = client.get("/api/v1/observability/summary", headers=employee).json()
    assert summary["scope"] == "user"
    kinds = summary["kinds"]
    assert kinds["agent"]["requests"] >= 1 and kinds["search"]["requests"] >= 1

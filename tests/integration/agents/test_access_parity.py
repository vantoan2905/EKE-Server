"""Search, chat and the agent give each demo user only evidence that user may read.

Requires EKE_TEST_DATABASE_URL with the demo fixture loaded.
"""

import os
from secrets import token_urlsafe
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from eke_ops.api.app import EkeApplication
from eke_ops.core.config import Settings
from eke_ops.modules.experiments.readable_chunks import ReadableChunks

QUESTION = "When is the Atlas pilot release, and what is its approved budget?"
EXPECTED = {
    "user-eng": {"chunk-atlas-release-1"},
    "user-fin": {"chunk-atlas-budget-1"},
    "user-cross": {"chunk-atlas-release-1", "chunk-atlas-budget-1"},
    "user-other": set(),
}


@pytest.fixture
def clients():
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
        if not connection.execute(text("SELECT 1 FROM eke_dev.users WHERE id='user-eng'")).first():
            pytest.skip("load the demo fixture into the test database")
    suffix, password = uuid4().hex, token_urlsafe()
    emails = {user: f"{user}-{suffix}@example.test" for user in EXPECTED}
    with TestClient(app) as client:
        try:
            headers = {}
            for user, email in emails.items():
                client.post(
                    "/api/v1/auth/register",
                    json={"email": email, "password": password, "display_name": "Parity"},
                )
                with engine.begin() as connection:
                    connection.execute(
                        text("UPDATE eke_dev.accounts SET user_id=:user WHERE email=:email"),
                        {"user": user, "email": email},
                    )
                token = client.post(
                    "/api/v1/auth/login", json={"email": email, "password": password}
                ).json()["access_token"]
                headers[user] = {"Authorization": f"Bearer {token}"}
            yield client, headers, app.state.services
        finally:
            with engine.begin() as connection:
                connection.execute(
                    text("DELETE FROM eke_dev.accounts WHERE email = ANY(:emails)"),
                    {"emails": list(emails.values())},
                )


def test_every_surface_stays_within_the_users_access(clients):
    client, headers, services = clients
    readable = ReadableChunks(services.engine)
    for user, expected in EXPECTED.items():
        allowed = readable(services.users.find_principal(user))
        search = client.post(
            "/api/v1/search", headers=headers[user], json={"query": QUESTION, "top_k": 10}
        ).json()
        chat = client.post(
            "/api/v1/chat/ask", headers=headers[user], json={"question": QUESTION, "top_k": 5}
        ).json()
        agent = client.post(
            "/api/v1/agent/ask", headers=headers[user], json={"question": QUESTION, "top_k": 3}
        ).json()
        searched = {hit["chunk_id"] for hit in search["hits"]}
        chatted = {item["chunk_id"] for item in chat["citations"]}
        cited = {item["chunk_id"] for item in agent["citations"]}
        assert searched <= allowed and chatted <= allowed and cited <= allowed, user
        # The agent cites exactly the evidence that answers the question for this user.
        assert cited == expected, (user, agent["answer"])
        assert expected <= searched, user
        if not expected:
            assert agent["terminated"] == "abstained"
            assert chat["citations"] == []
        assert all(step.get("query") != user for step in agent["steps"])

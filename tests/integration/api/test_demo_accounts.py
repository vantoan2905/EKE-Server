"""Exercise demo sessions against an explicitly configured PostgreSQL test database."""

import hashlib
import logging
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from secrets import token_urlsafe
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from eke_ops.api.app import EkeApplication
from eke_ops.api.dependencies import get_ocr_service
from eke_ops.core.config import Settings
from eke_ops.modules.ocr.service import ImageRecognitionService


@pytest.fixture
def client(tmp_path):
    database_url = os.getenv("EKE_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("set EKE_TEST_DATABASE_URL to a migrated test database")
    config = Settings(
        env={
            "DATABASE_URL": database_url,
            "ENABLE_DEMO_AUTH": "true",
            "ENABLE_DEMO_PASSWORD_RESET": "true",
            "DEMO_RESET_URL": "https://frontend.example.test/",
            "DEMO_RESET_DIRECTORY": str(tmp_path),
            "JWT_SECRET_KEY": token_urlsafe(48),
        }
    )
    app = EkeApplication(config)
    with TestClient(app) as test_client:
        yield test_client, app.state.services.engine


def read_reset_token(api):
    directory = Path(api.app.state.services.config.demo_reset_directory)
    (link,) = directory.glob("*.txt")
    assert link.stat().st_mode & 0o777 == 0o600
    return link.read_text().strip().split("#reset-password=", 1)[1]


def test_registration_login_and_revocation(client):
    password = token_urlsafe()
    api, engine = client
    email = f"test-{uuid4()}@example.com"
    try:
        response = api.post(
            "/api/v1/auth/register",
            json={"email": email.upper(), "password": password, "display_name": "Test"},
        )
        assert response.status_code == 201
        assert response.json()["email"] == email
        assert (
            api.post(
                "/api/v1/auth/register",
                json={"email": email, "password": password, "display_name": "Test"},
            ).status_code
            == 409
        )
        assert (
            api.post(
                "/api/v1/auth/login", json={"email": email, "password": token_urlsafe()}
            ).status_code
            == 401
        )
        assert (
            api.post(
                "/api/v1/auth/login", json={"email": "unknown@example.com", "password": password}
            ).status_code
            == 401
        )
        response = api.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert response.status_code == 200
        token = response.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        claims = jwt.decode(
            token, api.app.state.services.config.jwt_secret_key, algorithms=["HS256"]
        )
        assert claims["sub"] == response.json()["user"]["id"]
        assert api.get("/api/v1/auth/me", headers=headers).json()["email"] == email
        assert api.get("/auth/me", headers=headers).json()["email"] == email
        assert (
            api.get("/api/v1/documents", headers={**headers, "X-Demo-User": "user-fin"}).status_code
            == 403
        )
        with engine.connect() as connection:
            stored = connection.execute(
                text("SELECT password_hash FROM eke_dev.accounts WHERE email = :email"),
                {"email": email},
            ).scalar_one()
            assert password not in stored
            assert (
                connection.execute(
                    text("SELECT count(*) FROM eke_dev.account_sessions WHERE token_hash = :token"),
                    {"token": token},
                ).scalar_one()
                == 0
            )
        assert api.post("/api/v1/auth/logout", headers=headers).status_code == 204
        assert api.get("/api/v1/auth/me", headers=headers).status_code == 401
    finally:
        with engine.begin() as connection:
            connection.execute(
                text("DELETE FROM eke_dev.accounts WHERE email = :email"), {"email": email}
            )


def test_demo_auth_can_be_disabled(client, monkeypatch):
    password = token_urlsafe()
    api, _ = client
    monkeypatch.setattr(api.app.state.services.config, "enable_demo_auth", False)
    assert (
        api.post(
            "/api/v1/auth/login", json={"email": "test@example.com", "password": password}
        ).status_code
        == 503
    )


def test_guard_rejects_missing_expired_and_forged_tokens(client):
    api, _ = client
    assert api.get("/api/v1/documents").status_code == 401
    assert api.get("/api/v1/auth/me").status_code == 401
    now = datetime.now(UTC)
    claims = {"sub": "someone", "jti": "session", "iat": now, "exp": now - timedelta(seconds=1)}
    expired = jwt.encode(claims, api.app.state.services.config.jwt_secret_key, algorithm="HS256")
    claims["exp"] = now + timedelta(hours=1)
    forged = jwt.encode(claims, token_urlsafe(48), algorithm="HS256")
    for token in (expired, forged, "invalid"):
        assert (
            api.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code
            == 401
        )
    schema = api.get("/openapi.json").json()
    assert "security" not in schema["paths"]["/api/v1/auth/login"]["post"]
    assert "security" in schema["paths"]["/api/v1/documents"]["get"]


def test_document_identity_is_server_assigned(client):
    password = token_urlsafe()
    api, engine = client
    uid = str(uuid4())
    email = f"test-{uid}@example.com"
    org, user, workspace, document = (
        f"{kind}-{uid}" for kind in ("org", "user", "workspace", "document")
    )
    try:
        assert (
            api.post(
                "/api/v1/auth/register",
                json={"email": email, "password": password, "display_name": "Test"},
            ).status_code
            == 201
        )
        with engine.begin() as connection:
            connection.execute(
                text("INSERT INTO eke_dev.organizations(id, name) VALUES (:id, 'Test')"),
                {"id": org},
            )
            connection.execute(
                text(
                    "INSERT INTO eke_dev.users(id, organization_id, name, role) VALUES (:id, :org, 'Test', 'Employee')"
                ),
                {"id": user, "org": org},
            )
            connection.execute(
                text(
                    "INSERT INTO eke_dev.workspaces(id, organization_id, name) VALUES (:id, :org, 'Test')"
                ),
                {"id": workspace, "org": org},
            )
            connection.execute(
                text("""INSERT INTO eke_dev.documents(id, organization_id, workspace_id, title, version, owner_user_id, classification)
                VALUES (:id, :org, :workspace, 'Test document', 1, :user, 'internal')"""),
                {"id": document, "org": org, "workspace": workspace, "user": user},
            )
            connection.execute(
                text("UPDATE eke_dev.accounts SET user_id = :user WHERE email = :email"),
                {"user": user, "email": email},
            )
        token = api.post("/api/v1/auth/login", json={"email": email, "password": password}).json()[
            "access_token"
        ]
        response = api.get(
            f"/api/v1/documents/{document}",
            headers={"Authorization": f"Bearer {token}", "X-Demo-User": "someone-else"},
        )
        assert response.status_code == 200
        assert response.json()["id"] == document
        listing = api.get("/api/v1/documents", headers={"Authorization": f"Bearer {token}"})
        assert listing.status_code == 200
        assert [item["id"] for item in listing.json()] == [document]
        assert set(listing.json()[0]) == {"id", "title", "version", "classification"}
    finally:
        with engine.begin() as connection:
            connection.execute(
                text("DELETE FROM eke_dev.audit_events WHERE user_id = :user"), {"user": user}
            )
            connection.execute(
                text("DELETE FROM eke_dev.accounts WHERE email = :email"), {"email": email}
            )
            connection.execute(
                text("DELETE FROM eke_dev.documents WHERE id = :id"), {"id": document}
            )
            connection.execute(
                text("DELETE FROM eke_dev.workspaces WHERE id = :id"), {"id": workspace}
            )
            connection.execute(text("DELETE FROM eke_dev.users WHERE id = :id"), {"id": user})
            connection.execute(
                text("DELETE FROM eke_dev.organizations WHERE id = :id"), {"id": org}
            )


def test_demo_password_reset_is_one_time_and_revokes_sessions(client, caplog):
    password = token_urlsafe()
    new_password = token_urlsafe()
    api, engine = client
    email = f"reset-{uuid4()}@example.com"
    try:
        assert (
            api.post(
                "/api/v1/auth/register",
                json={"email": email, "password": password, "display_name": "Test"},
            ).status_code
            == 201
        )
        old_token = api.post(
            "/api/v1/auth/login", json={"email": email, "password": password}
        ).json()["access_token"]
        with caplog.at_level(logging.WARNING, logger="uvicorn.error"):
            unknown = api.post(
                "/api/v1/auth/forgot-password", json={"email": "unknown@example.com"}
            )
            known = api.post("/api/v1/auth/forgot-password", json={"email": email})
        assert known.status_code == unknown.status_code == 202
        assert known.json() == unknown.json()
        token = read_reset_token(api)
        assert token not in caplog.text and "#reset-password=" not in caplog.text
        assert (
            api.post(
                "/api/v1/auth/reset-password", json={"token": token, "password": new_password}
            ).status_code
            == 200
        )
        assert (
            api.post(
                "/api/v1/auth/reset-password", json={"token": token, "password": token_urlsafe()}
            ).status_code
            == 400
        )
        assert (
            api.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {old_token}"}).status_code
            == 401
        )
        assert (
            api.post("/api/v1/auth/login", json={"email": email, "password": password}).status_code
            == 401
        )
        assert (
            api.post(
                "/api/v1/auth/login", json={"email": email, "password": new_password}
            ).status_code
            == 200
        )
    finally:
        with engine.begin() as connection:
            connection.execute(
                text("DELETE FROM eke_dev.accounts WHERE email = :email"), {"email": email}
            )


def test_demo_reset_is_explicitly_disabled(client, monkeypatch):
    api, _ = client
    monkeypatch.setattr(api.app.state.services.config, "enable_demo_password_reset", False)
    assert (
        api.post("/api/v1/auth/forgot-password", json={"email": "test@example.com"}).status_code
        == 503
    )


def test_reset_link_expires_and_is_replaced_by_new_request(client, caplog):
    password = token_urlsafe()
    new_password = token_urlsafe()
    api, engine = client
    email = f"reset-{uuid4()}@example.com"
    try:
        assert (
            api.post(
                "/api/v1/auth/register",
                json={"email": email, "password": password, "display_name": "Test"},
            ).status_code
            == 201
        )
        tokens = []
        for _ in range(2):
            assert (
                api.post("/api/v1/auth/forgot-password", json={"email": email}).status_code == 202
            )
            tokens.append(read_reset_token(api))
        assert all(token not in caplog.text for token in tokens)
        assert len(tokens) == 2
        assert (
            api.post(
                "/api/v1/auth/reset-password", json={"token": tokens[0], "password": new_password}
            ).status_code
            == 400
        )
        with engine.begin() as connection:
            connection.execute(
                text(
                    "UPDATE eke_dev.password_reset_tokens SET expires_at = now() - interval '1 second' WHERE token_hash = :token"
                ),
                {"token": hashlib.sha256(tokens[1].encode()).hexdigest()},
            )
        assert (
            api.post(
                "/api/v1/auth/reset-password", json={"token": tokens[1], "password": new_password}
            ).status_code
            == 400
        )
    finally:
        with engine.begin() as connection:
            connection.execute(
                text("DELETE FROM eke_dev.accounts WHERE email = :email"), {"email": email}
            )


def test_authenticated_account_can_submit_image_to_ocr(client):
    password = token_urlsafe()
    api, engine = client
    email = f"ocr-{uuid4()}@example.com"
    image = b"\x89PNG\r\n\x1a\nimage"
    api.app.dependency_overrides[get_ocr_service] = lambda: ImageRecognitionService(
        lambda path: {
            "text": "recognized",
            "provider": "test",
            "regions": [],
            "metadata": {},
        }
    )
    try:
        assert (
            api.post(
                "/api/v1/auth/register",
                json={"email": email, "password": password, "display_name": "OCR"},
            ).status_code
            == 201
        )
        token = api.post("/api/v1/auth/login", json={"email": email, "password": password}).json()[
            "access_token"
        ]
        result = api.post(
            "/api/v1/ocr/recognize",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": ("scan.png", image, "image/png")},
        )
        assert result.status_code == 200
        assert result.json()["text"] == "recognized"
    finally:
        with engine.begin() as connection:
            connection.execute(
                text("DELETE FROM eke_dev.accounts WHERE email = :email"), {"email": email}
            )


def test_rag_only_uses_authorized_evidence(client):
    password = token_urlsafe()
    api, engine = client
    uid = str(uuid4())
    email = f"rag-{uid}@example.com"
    org, other, user, workspace, other_workspace = (
        f"{kind}-{uid}" for kind in ("org", "other", "user", "workspace", "other-workspace")
    )
    docs = {
        kind: f"{kind}-{uid}"
        for kind in (
            "allowed",
            "finance",
            "secret",
            "wrong-project",
            "wrong-workspace",
            "other-tenant",
        )
    }
    chunks = {kind: f"chunk-{doc}" for kind, doc in docs.items()}
    try:
        assert (
            api.post(
                "/api/v1/auth/register",
                json={"email": email, "password": password, "display_name": "RAG"},
            ).status_code
            == 201
        )
        with engine.begin() as connection:
            connection.execute(
                text("INSERT INTO eke_dev.organizations(id, name) VALUES (:id, :name)"),
                [{"id": org, "name": "Main"}, {"id": other, "name": "Other"}],
            )
            connection.execute(
                text(
                    "INSERT INTO eke_dev.users(id, organization_id, name, role, departments, projects) VALUES (:id, :org, 'User', 'Employee', ARRAY['engineering'], ARRAY['atlas'])"
                ),
                {"id": user, "org": org},
            )
            connection.execute(
                text(
                    "INSERT INTO eke_dev.workspaces(id, organization_id, name) VALUES (:id, :org, :name)"
                ),
                [
                    {"id": workspace, "org": org, "name": "Main"},
                    {"id": other_workspace, "org": other, "name": "Other"},
                ],
            )
            for kind, doc in docs.items():
                document_org = other if kind == "other-tenant" else org
                doc_workspace = (
                    other_workspace if kind in ("wrong-workspace", "other-tenant") else workspace
                )
                department = ["finance"] if kind == "finance" else ["engineering"]
                classification = "secret" if kind == "secret" else "confidential"
                connection.execute(
                    text("""INSERT INTO eke_dev.documents(id, organization_id, workspace_id, title, version, owner_user_id, classification, departments, projects)
                    VALUES (:id, :org, :workspace, :title, 1, :user, :classification, :departments, :projects)"""),
                    {
                        "id": doc,
                        "org": document_org,
                        "workspace": doc_workspace,
                        "title": kind,
                        "user": user,
                        "classification": classification,
                        "departments": department,
                        "projects": ["other"] if kind == "wrong-project" else ["atlas"],
                    },
                )
                connection.execute(
                    text(
                        "INSERT INTO eke_dev.document_chunks(id, document_id, text) VALUES (:id, :doc, :text)"
                    ),
                    {"id": chunks[kind], "doc": doc, "text": f"atlas {kind} sensitive evidence"},
                )
            connection.execute(
                text("UPDATE eke_dev.accounts SET user_id = :user WHERE email = :email"),
                {"user": user, "email": email},
            )
        token = api.post("/api/v1/auth/login", json={"email": email, "password": password}).json()[
            "access_token"
        ]
        headers = {"Authorization": f"Bearer {token}"}
        response = api.post("/api/v1/chat/ask", headers=headers, json={"question": "atlas"})
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["answer_mode"] == "extractive"
        assert [item["chunk_id"] for item in payload["citations"]] == [chunks["allowed"]]
        assert "allowed" in payload["answer"]
        assert all(
            kind not in payload["answer"]
            for kind in ("finance", "secret", "wrong-project", "wrong-workspace", "other-tenant")
        )
        assert api.post("/api/v1/chat/ask", json={"question": "atlas"}).status_code == 401
        empty = api.post("/api/v1/chat/ask", headers=headers, json={"question": "nonexistentword"})
        assert empty.status_code == 200 and empty.json()["citations"] == []
        assert "enough authorized evidence" in empty.json()["answer"]
        with engine.begin() as connection:
            connection.execute(
                text("UPDATE eke_dev.users SET role = 'Unknown' WHERE id = :id"), {"id": user}
            )
        denied = api.post("/api/v1/chat/ask", headers=headers, json={"question": "atlas"})
        assert denied.status_code == 403
        with engine.connect() as connection:
            reason = connection.execute(
                text(
                    "SELECT reason FROM eke_dev.audit_events WHERE user_id = :id AND resource_type = 'search' AND allowed = false ORDER BY id DESC LIMIT 1"
                ),
                {"id": user},
            ).scalar_one()
            assert reason == "role_denied"
    finally:
        with engine.begin() as connection:
            connection.execute(
                text("DELETE FROM eke_dev.audit_events WHERE user_id = :user"), {"user": user}
            )
            connection.execute(
                text("DELETE FROM eke_dev.accounts WHERE email = :email"), {"email": email}
            )
            connection.execute(
                text("DELETE FROM eke_dev.document_chunks WHERE id = ANY(:ids)"),
                {"ids": list(chunks.values())},
            )
            connection.execute(
                text("DELETE FROM eke_dev.documents WHERE id = ANY(:ids)"),
                {"ids": list(docs.values())},
            )
            connection.execute(
                text("DELETE FROM eke_dev.workspaces WHERE id = ANY(:ids)"),
                {"ids": [workspace, other_workspace]},
            )
            connection.execute(text("DELETE FROM eke_dev.users WHERE id = :id"), {"id": user})
            connection.execute(
                text("DELETE FROM eke_dev.organizations WHERE id = ANY(:ids)"),
                {"ids": [org, other]},
            )


def test_ocr_images_are_persisted_and_private(client):
    from io import BytesIO

    from PIL import Image

    from eke_ops.api.dependencies import get_markdown_service
    from eke_ops.modules.ocr.markdown import MarkdownResult
    from eke_ops.modules.ocr.service import MarkdownService

    api, engine = client
    emails = [f"images-{uuid4()}@example.test" for _ in range(2)]
    payload = BytesIO()
    Image.new("RGB", (3, 3), "blue").save(payload, format="PNG")
    image = payload.getvalue()
    markdown = "# Output\n\n$a^2$\n\n![Figure](images/test.png)"

    class FixtureEngine:
        def convert(self, path, media_type):
            return MarkdownResult(markdown, 1, "fixture", False, images={"images/test.png": image})

    api.app.dependency_overrides[get_markdown_service] = lambda: MarkdownService(
        FixtureEngine(), save_images=api.app.state.services.ocr_images.save
    )
    try:
        headers = []
        for email in emails:
            credentials = {"email": email, "password": token_urlsafe()}
            assert (
                api.post(
                    "/api/v1/auth/register", json={**credentials, "display_name": "OCR Test"}
                ).status_code
                == 201
            )
            token = api.post("/api/v1/auth/login", json=credentials).json()["access_token"]
            headers.append({"Authorization": f"Bearer {token}"})
        result = api.post(
            "/api/v1/ocr/markdown",
            headers=headers[0],
            files={"file": ("sample.png", image, "image/png")},
        )
        assert result.status_code == 200
        assert result.json()["markdown"] == markdown
        path = "/api/v1" + result.json()["image_urls"]["images/test.png"]
        assert api.get(path).status_code == 401
        assert api.get(path, headers=headers[1]).status_code == 404
        saved = api.get(path, headers=headers[0])
        assert saved.content == image
        assert saved.headers["content-type"] == "image/png"
        assert saved.headers["cache-control"] == "private, no-store"
    finally:
        with engine.begin() as connection:
            connection.execute(
                text("DELETE FROM eke_dev.accounts WHERE email = ANY(:emails)"), {"emails": emails}
            )

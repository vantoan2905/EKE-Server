"""Exercise the authenticated document lifecycle against a migrated test database."""

import json
import os
from secrets import token_urlsafe
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from eke_ops.api.app import EkeApplication
from eke_ops.core.config import Settings

PDF = b"%PDF-1.7\n<< /Type /Page /Parent 1 0 R >>\n%%EOF"


def test_authorized_library_version_chat_and_graph():
    database_url = os.getenv("EKE_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("set EKE_TEST_DATABASE_URL to a migrated test database")
    app = EkeApplication(
        Settings(
            env={
                "DATABASE_URL": database_url,
                "ENABLE_DEMO_AUTH": "true",
                "JWT_SECRET_KEY": token_urlsafe(48),
                "OCR_MARKDOWN_ENGINE": "mock",
            }
        )
    )
    engine = app.state.services.engine
    suffix = uuid4().hex
    org, workspace, admin = (f"{prefix}-{suffix}" for prefix in ("org", "ws", "admin"))
    emails = [f"admin-{suffix}@example.test", f"reader-{suffix}@example.test"]
    password = token_urlsafe()
    with TestClient(app) as client:
        try:
            assert client.get("/api/v1/identity/me").status_code == 401
            for email in emails:
                assert (
                    client.post(
                        "/auth/register",
                        json={
                            "email": email,
                            "password": password,
                            "display_name": "Knowledge test",
                        },
                    ).status_code
                    == 201
                )
            with engine.begin() as connection:
                connection.execute(
                    text("INSERT INTO eke_dev.organizations(id,name) VALUES (:id,'Test')"),
                    {"id": org},
                )
                connection.execute(
                    text("""
                    INSERT INTO eke_dev.workspaces(id,organization_id,name) VALUES (:id,:org,'Test workspace')
                """),
                    {"id": workspace, "org": org},
                )
                connection.execute(
                    text("""
                    INSERT INTO eke_dev.users(id,organization_id,name,role,departments,projects)
                    VALUES (:id,:org,'Admin','Organization Admin',ARRAY['finance'],ARRAY['atlas'])
                """),
                    {"id": admin, "org": org},
                )
                connection.execute(
                    text("UPDATE eke_dev.accounts SET user_id=:user WHERE email=:email"),
                    {"user": admin, "email": emails[0]},
                )

            def headers(email):
                login = client.post("/auth/login", json={"email": email, "password": password})
                return {"Authorization": f"Bearer {login.json()['access_token']}"}

            administrator, reader = map(headers, emails)
            assert client.get("/identity/me", headers=reader).status_code == 403
            member = client.post(
                f"/organizations/{org}/members",
                headers=administrator,
                json={
                    "email": emails[1],
                    "role": "Employee",
                    "departments": ["finance"],
                    "projects": ["atlas"],
                },
            )
            assert member.status_code == 201, member.text
            user_id = member.json()["user_id"]
            assert client.get("/identity/me", headers=reader).json()["user_id"] == user_id
            metadata = {
                "title": "Atlas invoice",
                "workspace_id": workspace,
                "classification": "confidential",
                "departments": ["finance"],
                "projects": ["atlas"],
                "tags": ["invoice"],
            }
            assert (
                client.post(
                    "/documents",
                    headers=reader,
                    data={"metadata": json.dumps(metadata)},
                    files={"file": ("invoice.pdf", PDF, "application/pdf")},
                ).status_code
                == 403
            )
            recognized = client.post(
                "/ocr/markdown?persist=true",
                headers=administrator,
                files={"file": ("invoice.pdf", PDF, "application/pdf")},
            )
            assert recognized.status_code == 200, recognized.text
            draft = recognized.json()
            assert draft["ocr_run_id"]
            accepted = client.post(
                "/documents",
                headers=administrator,
                data={
                    "metadata": json.dumps(
                        {
                            **metadata,
                            "ocr_run_id": draft["ocr_run_id"],
                            "extract_fields": True,
                            "review_markdown": "Atlas reviewed OCR draft",
                        }
                    )
                },
            )
            assert accepted.status_code == 202, accepted.text
            document_id, version_id = accepted.json()["document_id"], accepted.json()["version_id"]
            job = accepted.json()["id"]
            assert app.state.services.ingestion.process_next()
            status = client.get(
                f"/documents/{document_id}/jobs/{job}", headers=administrator
            ).json()
            assert status["status"] == "succeeded", status
            path = f"/documents/{document_id}/versions/{version_id}"
            detail = client.get(path, headers=administrator).json()
            assert detail["status"] == "review"
            assert detail["raw_markdown"] == draft["markdown"]
            assert detail["markdown"] == "Atlas reviewed OCR draft"
            assert client.get(path, headers=reader).status_code == 404
            revised = client.patch(
                path + "/review",
                headers=administrator,
                json={
                    "revision": detail["revision"],
                    "markdown": "Atlas payment: 750 VND",
                    "reviewed_values": [],
                },
            )
            assert revised.status_code == 200, revised.text
            published = client.post(
                path + "/publish",
                headers=administrator,
                json={"revision": revised.json()["revision"]},
            )
            assert published.status_code == 200, published.text
            assert client.get(path + "/file", headers=reader).content == PDF
            search = client.post("/documents/search", headers=reader, json={"query": "Atlas"})
            assert search.json()["documents"][0]["id"] == document_id
            ask = {"question": "payment", "document_id": document_id, "version_id": version_id}
            answer = client.post("/chat/ask", headers=reader, json=ask)
            assert answer.status_code == 200, answer.text
            assert answer.json()["citations"][0]["version_id"] == version_id
            assert "750" in answer.json()["answer"]
            second = client.post(
                f"/documents/{document_id}/versions",
                headers=administrator,
                files={"file": ("revision.pdf", PDF, "application/pdf")},
            )
            assert second.status_code == 202, second.text
            assert app.state.services.ingestion.process_next()
            second_path = f"/documents/{document_id}/versions/{second.json()['version_id']}"
            detail2 = client.get(second_path, headers=administrator).json()
            reviewed = client.patch(
                second_path + "/review",
                headers=administrator,
                json={
                    "revision": detail2["revision"],
                    "markdown": "Atlas payment: 100 VND",
                    "reviewed_values": [],
                },
            )
            assert reviewed.status_code == 200, reviewed.text
            assert (
                client.post(
                    second_path + "/publish",
                    headers=administrator,
                    json={"revision": reviewed.json()["revision"]},
                ).status_code
                == 200
            )
            historical = client.post("/chat/ask", headers=reader, json=ask)
            assert historical.status_code == 200, historical.text
            assert "750" in historical.json()["answer"]
            restored = client.post(path + "/restore", headers=administrator)
            assert restored.status_code == 200, restored.text
            assert (
                restored.json()["number"] == 3
                and restored.json()["markdown"] == "Atlas payment: 750 VND"
            )
            current_path = f"/documents/{document_id}/versions/{restored.json()['id']}"
            draft_edit = client.post(current_path + "/edit", headers=administrator)
            assert draft_edit.status_code == 201, draft_edit.text
            competing_edit = client.post(current_path + "/edit", headers=administrator)
            assert competing_edit.status_code == 201, competing_edit.text
            edit = draft_edit.json()
            assert edit["status"] == "review" and edit["parent_id"] == restored.json()["id"]
            edit_path = f"/documents/{document_id}/versions/{edit['id']}"
            assert client.get(edit_path, headers=reader).status_code == 404
            corrected = client.patch(
                edit_path + "/review",
                headers=administrator,
                json={"revision": edit["revision"], "markdown": "Atlas payment: 900 VND"},
            )
            assert corrected.status_code == 200, corrected.text
            published_edit = client.post(
                edit_path + "/publish",
                headers=administrator,
                json={"revision": corrected.json()["revision"]},
            )
            assert published_edit.status_code == 200, published_edit.text
            competing = competing_edit.json()
            competing_path = f"/documents/{document_id}/versions/{competing['id']}"
            conflict = client.post(
                competing_path + "/publish",
                headers=administrator,
                json={"revision": competing["revision"]},
            )
            assert conflict.status_code == 409, conflict.text
            assert client.get(edit_path + "/file", headers=reader).content == PDF
            graph = client.get("/graph/explore", headers=reader).json()
            assert any(node["label"] == "Atlas invoice" for node in graph["nodes"])
            assert graph["edges"]
            unrelated_id = f"000-{suffix}"
            with engine.begin() as connection:
                connection.execute(
                    text("""
                    INSERT INTO eke_dev.documents
                        (id, title, version, classification, organization_id, workspace_id,
                         owner_user_id, departments, projects)
                    VALUES (:id,'Unrelated document',1,'internal',:org,:workspace,:admin,
                            ARRAY[]::text[],ARRAY[]::text[])
                    """),
                    {"id": unrelated_id, "org": org, "workspace": workspace, "admin": admin},
                )
            first = client.get("/graph/explore?limit=1", headers=reader).json()
            assert any(node["label"] == "Unrelated document" for node in first["nodes"])
            found = client.get("/graph/explore?query=Atlas%20invoice&limit=1", headers=reader)
            assert found.status_code == 200, found.text
            assert any(node["label"] == "Atlas invoice" for node in found.json()["nodes"])
            filtered = client.post(
                "/documents/search",
                headers=reader,
                json={"tag": "invoice", "workspace_id": workspace},
            )
            assert filtered.status_code == 200, filtered.text
            assert filtered.json()["total"] == 1
            for media_type, count in [("application/pdf", 1), ("image/png", 0)]:
                by_format = client.post(
                    "/documents/search", headers=reader, json={"media_type": media_type}
                )
                assert by_format.status_code == 200, by_format.text
                assert by_format.json()["total"] == count
            with engine.begin() as connection:
                connection.execute(
                    text("DELETE FROM eke_dev.documents WHERE id=:id"), {"id": unrelated_id}
                )
            permissions = {**metadata, "restricted_access": True, "granted_users": [admin]}
            permissions = {
                key: permissions[key]
                for key in (
                    "classification",
                    "departments",
                    "projects",
                    "restricted_access",
                    "granted_users",
                )
            }
            restricted = client.patch(
                f"/documents/{document_id}/access", headers=administrator, json=permissions
            )
            assert restricted.status_code == 200, restricted.text
            assert client.get(path + "/file", headers=reader).status_code == 404
            assert client.post("/chat/ask", headers=reader, json=ask).status_code == 404
            assert client.get("/graph/explore", headers=reader).json()["nodes"] == []
        finally:
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "DELETE FROM eke_dev.document_chunks WHERE document_id IN (SELECT id FROM eke_dev.documents WHERE organization_id=:org)"
                    ),
                    {"org": org},
                )
                connection.execute(
                    text("DELETE FROM eke_dev.documents WHERE organization_id=:org"), {"org": org}
                )
                connection.execute(
                    text("DELETE FROM eke_dev.audit_events WHERE organization_id=:org"),
                    {"org": org},
                )
                connection.execute(
                    text("DELETE FROM eke_dev.accounts WHERE email=ANY(:emails)"),
                    {"emails": emails},
                )
                connection.execute(
                    text("DELETE FROM eke_dev.users WHERE organization_id=:org"), {"org": org}
                )
                connection.execute(
                    text("DELETE FROM eke_dev.workspaces WHERE organization_id=:org"), {"org": org}
                )
                connection.execute(
                    text("DELETE FROM eke_dev.organizations WHERE id=:org"), {"org": org}
                )

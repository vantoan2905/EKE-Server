from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from eke_ops.api.app import app
from eke_ops.infrastructure.auth.guard import authenticate
from eke_ops.modules.ocr import controller, service
from eke_ops.modules.ocr.markdown import MockMarkdownEngine

PNG = b"\x89PNG\r\n\x1a\n" + b"image-data"


def pdf(pages: int) -> bytes:
    objects = b"".join(b"<< /Type /Page /Parent 1 0 R >>\n" for _ in range(pages))
    return b"%PDF-1.7\n<< /Type /Pages /Count " + str(pages).encode() + b" >>\n" + objects + b"%%EOF"


@pytest.fixture
def client():
    app.dependency_overrides[authenticate] = lambda: None
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def test_markdown_requires_authentication():
    with TestClient(app) as anonymous:
        response = anonymous.post("/api/v1/ocr/markdown", files={"file": ("scan.png", PNG, "image/png")})
    assert response.status_code == 401


def test_image_returns_mock_markdown(client):
    response = client.post("/api/v1/ocr/markdown", files={"file": ("../../hóa đơn.png", PNG, "image/png")})
    assert response.status_code == 200
    body = response.json()
    assert body["is_mock"] is True and body["engine"] == "mock"
    assert body["media_type"] == "image/png" and body["pages"] == 1
    assert body["filename"] == "hóa đơn.png"
    assert body["markdown"].startswith("> **Mock OCR result.**")
    assert "# HÓA ĐƠN BÁN HÀNG" in body["markdown"] and "| STT |" in body["markdown"]


def test_pdf_pages_are_counted_and_capped(client):
    three = client.post("/api/v1/ocr/markdown", files={"file": ("a.pdf", pdf(3), "application/pdf")}).json()
    assert three["media_type"] == "application/pdf" and three["pages"] == 3
    assert "<!-- page 3 -->" in three["markdown"] and "<!-- page 4 -->" not in three["markdown"]
    seven = client.post("/api/v1/ocr/markdown", files={"file": ("b.pdf", pdf(7), "application/pdf")}).json()
    assert seven["pages"] == 7
    assert "<!-- page 5 -->" in seven["markdown"] and "<!-- page 6 -->" not in seven["markdown"]
    assert "2 more page(s) omitted" in seven["markdown"]


def test_type_comes_from_content_not_from_the_client(client):
    # A GIF declared as PNG, and a PNG declared as PDF
    gif = client.post("/api/v1/ocr/markdown", files={"file": ("x.png", b"GIF89a....", "image/png")})
    assert gif.status_code == 415 and gif.json()["detail"] == "unsupported file format"
    png = client.post("/api/v1/ocr/markdown", files={"file": ("x.pdf", PNG, "application/pdf")})
    assert png.json()["media_type"] == "image/png"


def test_size_limit_and_temporary_file_removed(client, monkeypatch):
    seen = []
    real = service.to_markdown
    def spy(path, media_type):
        seen.append(path)
        return real(path, media_type)
    monkeypatch.setattr(controller.service, "to_markdown", spy)
    assert client.post("/api/v1/ocr/markdown", files={"file": ("a.png", PNG, "image/png")}).status_code == 200
    assert seen and not Path(seen[0]).exists()
    monkeypatch.setattr(controller, "MAX_BYTES", len(PNG) - 1)
    response = client.post("/api/v1/ocr/markdown", files={"file": ("a.png", PNG, "image/png")})
    assert response.status_code == 413 and response.json()["detail"] == "file exceeds 25 MB"


def test_engine_is_selected_by_setting(monkeypatch):
    service.get_markdown_engine.cache_clear()
    monkeypatch.setattr(service.settings, "ocr_markdown_engine", "missing")
    with pytest.raises(ValueError, match="OCR_MARKDOWN_ENGINE"):
        service.get_markdown_engine()
    service.get_markdown_engine.cache_clear()
    monkeypatch.setattr(service.settings, "ocr_markdown_engine", "mock")
    assert isinstance(service.get_markdown_engine(), MockMarkdownEngine)

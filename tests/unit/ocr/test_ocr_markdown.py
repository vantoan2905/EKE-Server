from unittest.mock import Mock

import pytest
from eke_ocr_local.models.markdown_location import MarkdownLocation
from eke_sdk import OCRMode, OCRModeCatalog, OCRResult, ProviderUnavailableError
from fastapi.testclient import TestClient

from eke_ops.api.app import app
from eke_ops.api.dependencies import get_markdown_service
from eke_ops.infrastructure.auth.guard import authenticate
from eke_ops.modules.ocr import service
from eke_ops.modules.ocr.markdown import MockMarkdownEngine
from eke_ops.modules.ocr.markdown.sdk_engine import SDKMarkdownEngine

PNG = b"\x89PNG\r\n\x1a\n" + b"image-data"


def pdf(pages: int) -> bytes:
    objects = b"".join(b"<< /Type /Page /Parent 1 0 R >>\n" for _ in range(pages))
    return (
        b"%PDF-1.7\n<< /Type /Pages /Count " + str(pages).encode() + b" >>\n" + objects + b"%%EOF"
    )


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
        response = anonymous.post(
            "/api/v1/ocr/markdown", files={"file": ("scan.png", PNG, "image/png")}
        )
        assert anonymous.get("/api/v1/ocr/modes").status_code == 401
    assert response.status_code == 401


def test_image_returns_mock_markdown(client):
    response = client.post(
        "/api/v1/ocr/markdown", files={"file": ("../../hóa đơn.png", PNG, "image/png")}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["is_mock"] is True and body["engine"] == "mock"
    assert body["media_type"] == "image/png" and body["pages"] == 1
    assert body["filename"] == "hóa đơn.png"
    assert body["markdown"].startswith("> **Mock OCR result.**")
    assert "# HÓA ĐƠN BÁN HÀNG" in body["markdown"] and "| STT |" in body["markdown"]


def test_pdf_pages_are_counted_and_capped(client):
    three = client.post(
        "/api/v1/ocr/markdown", files={"file": ("a.pdf", pdf(3), "application/pdf")}
    ).json()
    assert three["media_type"] == "application/pdf" and three["pages"] == 3
    assert "<!-- page 3 -->" in three["markdown"] and "<!-- page 4 -->" not in three["markdown"]
    seven = client.post(
        "/api/v1/ocr/markdown", files={"file": ("b.pdf", pdf(7), "application/pdf")}
    ).json()
    assert seven["pages"] == 7
    assert "<!-- page 5 -->" in seven["markdown"] and "<!-- page 6 -->" not in seven["markdown"]
    assert "2 more page(s) omitted" in seven["markdown"]


def test_type_comes_from_content_not_from_the_client(client):
    # A GIF declared as PNG, and a PNG declared as PDF
    gif = client.post("/api/v1/ocr/markdown", files={"file": ("x.png", b"GIF89a....", "image/png")})
    assert gif.status_code == 415 and gif.json()["detail"] == "unsupported file format"
    png = client.post("/api/v1/ocr/markdown", files={"file": ("x.pdf", PNG, "application/pdf")})
    assert png.json()["media_type"] == "image/png"


def test_size_limit_and_temporary_file_removed(client):
    engine = Mock(wraps=MockMarkdownEngine())
    app.dependency_overrides[get_markdown_service] = lambda: service.MarkdownService(engine)
    assert (
        client.post("/api/v1/ocr/markdown", files={"file": ("a.png", PNG, "image/png")}).status_code
        == 200
    )
    assert not engine.convert.call_args.args[0].exists()
    app.dependency_overrides[get_markdown_service] = lambda: service.MarkdownService(
        engine, max_bytes=len(PNG) - 1
    )
    response = client.post("/api/v1/ocr/markdown", files={"file": ("a.png", PNG, "image/png")})
    assert response.status_code == 413 and response.json()["detail"] == "file exceeds 25 MB"


def test_engine_is_selected_by_setting():
    with pytest.raises(ValueError, match="OCR_MARKDOWN_ENGINE"):
        service.get_markdown_engine("missing")
    assert isinstance(service.get_markdown_engine("mock"), MockMarkdownEngine)


@pytest.mark.parametrize(
    ("engine", "content", "filename", "media_type", "pages"),
    [
        ("tesseract", PNG, "scan.png", "image/png", 1),
        ("paddleocr", PNG, "scan.png", "image/png", 1),
        ("marker", pdf(2), "scan.pdf", "application/pdf", 2),
        ("mineru", pdf(2), "scan.pdf", "application/pdf", 2),
    ],
)
def test_explicit_mode_uses_shared_markdown_result(
    client, monkeypatch, engine, content, filename, media_type, pages
):
    mock = Mock()
    location = MarkdownLocation(0, 12, 2, (0.125, 0.25, 0.75, 0.5))
    mock.return_value.recognize.return_value = OCRResult(
        engine, metadata={"pages": pages}, markdown="# Recognized",
        source_locations=(location,) if engine == "mineru" else (),
    )
    monkeypatch.setattr("eke_ops.modules.ocr.markdown.sdk_engine.OCR", mock)
    service.get_markdown_engine.cache_clear()
    try:
        response = client.post(
            "/api/v1/ocr/markdown",
            params={"engine": engine},
            files={"file": (filename, content, media_type)},
        )
        assert response.status_code == 200
        assert response.json() == {
            "markdown": "# Recognized",
            "filename": filename,
            "media_type": media_type,
            "pages": pages,
            "engine": engine,
            "is_mock": False,
            "image_urls": {},
            "source_locations": [
                {"start": 0, "end": 12, "page": 2, "bbox": [0.125, 0.25, 0.75, 0.5]}
            ] if engine == "mineru" else [],
        }
        assert mock.call_args.args[0].provider == engine
        mock.return_value.recognize.assert_called_once()
    finally:
        service.get_markdown_engine.cache_clear()


def test_explicit_mode_rejects_unknown_and_incompatible_inputs(client):
    assert (
        client.post(
            "/api/v1/ocr/markdown?engine=unknown", files={"file": ("scan.png", PNG, "image/png")}
        ).status_code
        == 422
    )
    wrong_format = client.post(
        "/api/v1/ocr/markdown?engine=tesseract",
        files={"file": ("scan.png", pdf(1), "image/png")},
    )
    assert wrong_format.status_code == 415
    assert (
        wrong_format.json()["detail"] == "This OCR engine does not support the uploaded file type"
    )


def test_modes_are_discovered_through_the_sdk(client, monkeypatch):
    catalog = OCRModeCatalog((OCRMode("custom", file_types=("pdf",)),))
    monkeypatch.setattr("eke_ops.modules.ocr.controller.get_ocr_modes", lambda: catalog)
    response = client.get("/api/v1/ocr/modes")
    assert response.status_code == 200
    assert response.json() == {
        "count": 1,
        "modes": [{"name": "custom", "device": "cpu", "file_types": ["pdf"], "installed": True}],
    }


def test_missing_engine_returns_unavailable(client, monkeypatch):
    monkeypatch.setattr(SDKMarkdownEngine, "convert", Mock(side_effect=ProviderUnavailableError))
    response = client.post(
        "/api/v1/ocr/markdown?engine=mineru",
        files={"file": ("scan.png", PNG, "image/png")},
    )
    assert response.status_code == 503

from pathlib import Path

from fastapi.testclient import TestClient

from eke_ops.api.app import app
from eke_ops.api.dependencies import get_ocr_service
from eke_ops.infrastructure.auth.guard import authenticate
from eke_ops.modules.ocr.service import ImageRecognitionService, RecognitionUnavailable

PNG = b"\x89PNG\r\n\x1a\n" + b"image-data"


def test_ocr_requires_authentication():
    with TestClient(app) as client:
        assert (
            client.post(
                "/api/v1/ocr/recognize", files={"file": ("scan.png", PNG, "image/png")}
            ).status_code
            == 401
        )


def test_upload_is_processed_and_temporary_file_removed():
    seen = []

    def recognize(path):
        assert path.read_bytes() == PNG
        seen.append(path)
        return {"text": "hello", "provider": "fake", "regions": [], "metadata": {}}

    app.dependency_overrides[get_ocr_service] = lambda: ImageRecognitionService(recognize)
    app.dependency_overrides[authenticate] = lambda: None
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/ocr/recognize", files={"file": ("../../scan.png", PNG, "image/png")}
            )
            assert response.status_code == 200
            assert response.json()["text"] == "hello"
            assert not Path(seen[0]).exists()
            assert (
                client.post(
                    "/api/v1/ocr/recognize",
                    files={"file": ("scan.pdf", b"%PDF-1.0", "application/pdf")},
                ).status_code
                == 415
            )
    finally:
        app.dependency_overrides.clear()


def test_unavailable_engine_and_size_limit():
    def unavailable(path):
        raise RecognitionUnavailable("missing executable")

    app.dependency_overrides[get_ocr_service] = lambda: ImageRecognitionService(unavailable)
    app.dependency_overrides[authenticate] = lambda: None
    try:
        with TestClient(app) as client:
            assert (
                client.post(
                    "/ocr/recognize", files={"file": ("scan.png", PNG, "image/png")}
                ).status_code
                == 503
            )
            app.dependency_overrides[get_ocr_service] = lambda: ImageRecognitionService(
                unavailable, len(PNG) - 1
            )
            assert (
                client.post(
                    "/ocr/recognize", files={"file": ("scan.png", PNG, "image/png")}
                ).status_code
                == 413
            )
    finally:
        app.dependency_overrides.clear()

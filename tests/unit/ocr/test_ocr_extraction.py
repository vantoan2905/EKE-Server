import json

import httpx
from fastapi.testclient import TestClient

from eke_ops.api.app import EkeApplication
from eke_ops.core.config import Settings
from eke_ops.infrastructure.auth.guard import authenticate
from eke_ops.modules.ocr.extraction.source_blocks import MAX_BATCH_BYTES, prompt_batches, source_blocks


def application(**env: str) -> EkeApplication:
    return EkeApplication(Settings(env={"DATABASE_URL": "sqlite://", **env}))


def test_extraction_authentication_and_disabled_service():
    app = application()
    with TestClient(app) as client:
        assert client.post("/api/v1/ocr/extract", json={"markdown": "Invoice"}).status_code == 401
        app.dependency_overrides[authenticate] = lambda: None
        assert client.post("/api/v1/ocr/extract", json={"markdown": "Invoice"}).status_code == 503


def test_extraction_validates_evidence_and_returns_utf16_offsets(monkeypatch):
    app = application(OCR_SLM_BASE_URL="http://slm:8080/v1", OCR_SLM_MODEL="local-model")
    app.dependency_overrides[authenticate] = lambda: None
    markdown = "# Invoice 📄\n\nInvoice no: A-123\n\nTotal: 750 VND"
    candidates = [
        {"name": "invoice_number", "value": "A-123", "source": "block_1", "evidence": "Invoice no: A-123"},
        {"name": "total", "value": "750 VND", "source": "block_2", "evidence": "Total: 750 VND"},
        {"name": "fake_amount", "value": "999", "source": "block_2", "evidence": "Total: 999"},
        {"name": "wrong_page", "value": "A-123", "source": "block_2", "evidence": "Invoice no: A-123"},
    ]

    def completion(request: httpx.Request) -> httpx.Response:
        assert request.url == "http://slm:8080/v1/chat/completions"
        body = json.loads(request.content)
        assert body["model"] == "local-model"
        assert body["response_format"]["type"] == "json_schema"
        assert json.loads(body["messages"][1]["content"])[1]["markdown"] == "Invoice no: A-123"
        return httpx.Response(200, json={"choices": [{
            "finish_reason": "stop", "message": {"content": json.dumps({"fields": candidates})}
        }]})

    client_class = httpx.Client
    monkeypatch.setattr(
        "eke_ops.modules.ocr.extraction.service.httpx.Client",
        lambda **kwargs: client_class(transport=httpx.MockTransport(completion), **kwargs),
    )
    with TestClient(app) as client:
        response = client.post("/api/v1/ocr/extract", json={"markdown": markdown})
        assert response.status_code == 200
        data = response.json()
        assert data["model"] == "local-model"
        assert data["discarded"] == 2
        assert [field["value"] for field in data["fields"]] == ["A-123", "750 VND"]
        for field in data["fields"]:
            encoded = markdown.encode("utf-16-le")
            assert encoded[field["start"] * 2:field["end"] * 2].decode("utf-16-le") == field["value"]

        assert client.post("/api/v1/ocr/extract", json={"markdown": " "}).status_code == 422
        assert client.post("/api/v1/ocr/extract", json={"markdown": "x" * 32001}).status_code == 422


def test_prompt_batches_preserve_long_multilingual_documents():
    markdown = ("Tên khách hàng: Nguyễn Văn A\n\n" * 200) + ("ä" * 4000)
    blocks = source_blocks(markdown)
    assert all(markdown[block.start:block.start + len(block.text)] == block.text for block in blocks)
    batches = list(prompt_batches(blocks))
    assert len(batches) > 1
    assert [block for batch, _ in batches for block in batch] == blocks
    assert all(len(prompt.encode("utf-8")) <= MAX_BATCH_BYTES for _, prompt in batches)

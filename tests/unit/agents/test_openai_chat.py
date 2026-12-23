import json
from unittest.mock import Mock

import httpx
import pytest
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableLambda

from eke_ops.infrastructure.inference.openai_chat_model import OpenAIChatModel
from eke_ops.modules.agents.rag import ABSTAIN, chat_model_generator
from eke_ops.modules.chatbot.answer import ExtractiveAnswer
from eke_ops.modules.chatbot.answer_model_unavailable import AnswerModelUnavailable
from eke_ops.modules.chatbot.dto import AskRequest
from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.retrieval.ports import SearchHit


def test_openai_responses_request_and_authorized_citation(monkeypatch):
    client_class = httpx.Client
    requests = []

    def respond(request):
        requests.append((request, json.loads(request.content)))
        return httpx.Response(
            200,
            json={
                "status": "completed",
                "output": [
                    {"type": "reasoning", "summary": []},
                    {
                        "type": "message",
                        "role": "assistant",
                        "content": [{"type": "output_text", "text": "The total is 750 [S1]."}],
                    },
                ],
            },
        )

    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **options: client_class(transport=httpx.MockTransport(respond), **options),
    )
    model = OpenAIChatModel(
        api_key="test-key", model="gpt-6.1-terra", reasoning_effort="low"
    )
    retriever = Mock()
    retriever.search.return_value = [SearchHit("c1", "d1", "Invoice", 1, "Total: 750", 1.0)]
    answer = ExtractiveAnswer(
        retriever, openai_generator=chat_model_generator(model), default_mode="openai"
    )
    principal = Principal("u", "org", "Employee", frozenset(), frozenset())
    result = answer(principal, AskRequest(question="total"))

    assert result.answer_mode == "openai"
    assert result.answer == "The total is 750 [S1]."
    assert result.citations[0].reference == "S1"
    assert result.citations[0].chunk_id == "c1"
    request, payload = requests[0]
    assert str(request.url) == "https://api.openai.com/v1/responses"
    assert request.headers["Authorization"] == "Bearer test-key"
    assert payload["model"] == "gpt-6.1-terra"
    assert payload["store"] is False
    assert payload["reasoning"] == {"effort": "low"}
    assert payload["input"][0]["role"] == "developer"
    assert "[S1] Total: 750" in payload["input"][1]["content"]
    assert "test-key" not in repr(model)

    # The configured provider runs only when retrieval produced authorized evidence.
    retriever.search.return_value = []
    empty = answer(principal, AskRequest(question="unavailable"))
    assert empty.answer == ABSTAIN
    assert empty.citations == []
    assert len(requests) == 1

    retriever.search.return_value = [SearchHit("c1", "d1", "Invoice", 1, "Total: 750", 1.0)]
    extracted = answer(principal, AskRequest(question="total", mode="extractive"))
    assert extracted.answer_mode == "extractive"
    assert len(requests) == 1


def test_unconfigured_openai_and_invalid_references():
    principal = Principal("u", "org", "Employee", frozenset(), frozenset())
    retriever = Mock()
    retriever.search.return_value = [SearchHit("c1", "d1", "Invoice", 1, "Total: 750", 1.0)]
    with pytest.raises(AnswerModelUnavailable, match="OpenAI API is not configured"):
        ExtractiveAnswer(retriever, default_mode="openai")(principal, AskRequest(question="total"))
    retriever.search.assert_not_called()

    answer = ExtractiveAnswer(
        retriever, openai_generator=RunnableLambda(lambda _: "Unknown reference [S9].")
    )
    result = answer(principal, AskRequest(question="total", mode="openai"))
    assert result.answer == ABSTAIN and result.citations == []


def test_incomplete_openai_response_is_rejected(monkeypatch):
    client_class = httpx.Client
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **options: client_class(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(200, json={"status": "incomplete", "output": []})
            ),
            **options,
        ),
    )
    model = OpenAIChatModel(api_key="test-key", model="gpt-6.1-terra")
    with pytest.raises(RuntimeError, match="Invalid OpenAI response"):
        model.invoke([SystemMessage(content="Use evidence."), HumanMessage(content="Question")])

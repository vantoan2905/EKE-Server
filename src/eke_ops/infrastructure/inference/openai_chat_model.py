"""LangChain adapter for the OpenAI Responses API."""

import httpx
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import SecretStr


class OpenAIChatModel(BaseChatModel):
    api_key: SecretStr
    model: str
    reasoning_effort: str = ""

    @property
    def _llm_type(self) -> str:
        return "openai-responses"

    def _generate(
        self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs
    ) -> ChatResult:
        roles = {"human": "user", "system": "developer", "ai": "assistant"}
        payload = {
            "model": self.model,
            "input": [
                {"role": roles[message.type], "content": message.content} for message in messages
            ],
            "store": False,
            "max_output_tokens": 2048,
        }
        if self.reasoning_effort:
            payload["reasoning"] = {"effort": self.reasoning_effort}

        with httpx.Client(timeout=httpx.Timeout(120, connect=10)) as client:
            response = client.post(
                "https://api.openai.com/v1/responses",
                headers={"Authorization": f"Bearer {self.api_key.get_secret_value()}"},
                json=payload,
            )
            response.raise_for_status()
        try:
            result = response.json()
            if result["status"] != "completed":
                raise ValueError("Incomplete response")
            content = "\n".join(
                part["text"]
                for item in result["output"]
                if item["type"] == "message" and item["role"] == "assistant"
                for part in item["content"]
                if part["type"] == "output_text"
            ).strip()
        except (KeyError, TypeError, ValueError):
            raise RuntimeError("Invalid OpenAI response") from None
        if not content:
            raise RuntimeError("OpenAI returned no answer")
        usage = result.get("usage") or {}
        message = AIMessage(
            content=content,
            response_metadata={"model_name": self.model},
            usage_metadata={
                "input_tokens": int(usage.get("input_tokens", 0)),
                "output_tokens": int(usage.get("output_tokens", 0)),
                "total_tokens": int(usage.get("total_tokens", 0)),
            },
        )
        return ChatResult(generations=[ChatGeneration(message=message)])

"""LangChain adapter for the configured local chat completion endpoint."""

import httpx
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult


class LocalChatModel(BaseChatModel):
    base_url: str
    model: str

    @property
    def _llm_type(self) -> str:
        return "local-slm"

    def _generate(
        self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs
    ) -> ChatResult:
        roles = {"human": "user", "system": "system", "ai": "assistant"}
        with httpx.Client(trust_env=False, timeout=httpx.Timeout(120, connect=5)) as client:
            response = client.post(
                f"{self.base_url.rstrip('/')}/chat/completions",
                json={
                    "model": self.model,
                    "messages": [
                        {"role": roles[message.type], "content": message.content}
                        for message in messages
                    ],
                    "temperature": 0,
                    "max_tokens": 1200,
                    "chat_template_kwargs": {"enable_thinking": False},
                },
            )
            response.raise_for_status()
            body = response.json()
            content = body["choices"][0]["message"]["content"]
            usage = body.get("usage") or {}
            message = AIMessage(
                content=content,
                response_metadata={"model_name": self.model},
                usage_metadata={
                    "input_tokens": int(usage.get("prompt_tokens", 0)),
                    "output_tokens": int(usage.get("completion_tokens", 0)),
                    "total_tokens": int(usage.get("total_tokens", 0)),
                },
            )
            return ChatResult(generations=[ChatGeneration(message=message)])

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
            content = response.json()["choices"][0]["message"]["content"]
            return ChatResult(generations=[ChatGeneration(message=AIMessage(content=content))])

"""LLM providers: base interface and implementations."""

from __future__ import annotations

from abc import ABC, abstractmethod


class LLMProvider(ABC):
    """Abstract base for chat model providers."""

    @abstractmethod
    async def chat(
        self,
        *,
        messages: list[dict],
        response_format: dict | None = None,
        max_tokens: int = 800,
        temperature: float = 0.1,
    ) -> dict:
        """Send a chat completion request and return the parsed response."""
        raise NotImplementedError


class GroqProvider(LLMProvider):
    """Groq-hosted chat model provider."""

    def __init__(self, api_key: str, model: str):
        self.api_key = api_key
        self.model = model

    async def chat(self, *, messages, response_format=None, max_tokens=800, temperature=0.1) -> dict:
        from groq import Groq

        client = Groq(api_key=self.api_key)
        kwargs: dict = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if response_format is not None:
            kwargs["response_format"] = response_format
        response = client.chat.completions.create(**kwargs)
        content = response.choices[0].message.content
        return {"content": content, "model": self.model}


class OpenRouterProvider(LLMProvider):
    """Optional OpenRouter free-model fallback."""

    def __init__(self, api_key: str, model: str):
        self.api_key = api_key
        self.model = model

    async def chat(self, *, messages, response_format=None, max_tokens=800, temperature=0.1) -> dict:
        import httpx

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload: dict = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if response_format is not None:
            payload["response_format"] = response_format
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers=headers,
                json=payload,
                timeout=30.0,
            )
            resp.raise_for_status()
            data = resp.json()
        return {
            "content": data["choices"][0]["message"]["content"],
            "model": self.model,
        }

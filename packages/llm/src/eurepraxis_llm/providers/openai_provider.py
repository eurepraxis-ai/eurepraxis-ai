"""OpenAI, and any API that speaks its protocol.

DeepSeek is served by this same adapter with a different base URL, which is the
whole reason it is worth keeping the base URL configurable.
"""

from __future__ import annotations

from eurepraxis_research_model import Completion
from openai import AsyncOpenAI

from ..config import ProviderConfig

#: DeepSeek is OpenAI-protocol-compatible.
DEEPSEEK_BASE_URL = "https://api.deepseek.com"


class OpenAIProvider:
    name = "openai"

    def __init__(self, config: ProviderConfig) -> None:
        self.config = config
        self.client = AsyncOpenAI(
            api_key=config.api_key,
            **({"base_url": config.base_url} if config.base_url else {}),
        )

    async def complete(
        self,
        prompt: str,
        *,
        tier: str = "strong",
        system: str | None = None,
        max_tokens: int = 4096,
    ) -> Completion:
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        response = await self.client.chat.completions.create(
            model=self.config.model,
            messages=messages,  # type: ignore[arg-type]
            max_tokens=max_tokens,
        )

        usage = response.usage
        return Completion(
            text=response.choices[0].message.content or "",
            provider=self.name,
            model=response.model,
            input_tokens=usage.prompt_tokens if usage else None,
            output_tokens=usage.completion_tokens if usage else None,
        )


class DeepSeekProvider(OpenAIProvider):
    """DeepSeek speaks the OpenAI protocol, so only the endpoint differs."""

    name = "deepseek"

    def __init__(self, config: ProviderConfig) -> None:
        super().__init__(
            ProviderConfig(
                provider=config.provider,
                model=config.model,
                api_key=config.api_key,
                base_url=config.base_url or DEEPSEEK_BASE_URL,
                region=config.region,
            )
        )

"""Anthropic, via the official SDK."""

from __future__ import annotations

from anthropic import AsyncAnthropic
from eurepraxis_research_model import Completion

from ..base import TruncatedResponseError, with_retries
from ..config import ProviderConfig


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, config: ProviderConfig) -> None:
        self.config = config
        self.client = AsyncAnthropic(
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
        response = await with_retries(
            lambda: self.client.messages.create(
                model=self.config.model,
                max_tokens=max_tokens,
                messages=[{"role": "user", "content": prompt}],
                **({"system": system} if system else {}),
            )
        )

        text = "".join(block.text for block in response.content if block.type == "text")

        if not text.strip():
            raise TruncatedResponseError(
                f"{self.config.model} returned no text (stop_reason={response.stop_reason})"
            )

        return Completion(
            text=text,
            provider=self.name,
            model=response.model,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )

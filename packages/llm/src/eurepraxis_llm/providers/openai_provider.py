"""OpenAI, and any API that speaks its protocol.

DeepSeek and Amazon's Nova API are both served by this same adapter with a
different base URL, which is the whole reason it is worth keeping the base URL
configurable. Amazon offers Nova two ways: this bearer-token API, and Bedrock
Converse for AWS-native deployments — see `bedrock_provider`.
"""

from __future__ import annotations

from eurepraxis_research_model import Completion
from openai import AsyncOpenAI

from ..base import TruncatedResponseError, with_retries
from ..config import ProviderConfig

#: Both speak the OpenAI protocol.
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
NOVA_BASE_URL = "https://api.nova.amazon.com/v1"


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

        response = await with_retries(
            lambda: self.client.chat.completions.create(
                model=self.config.model,
                messages=messages,  # type: ignore[arg-type]
                max_tokens=max_tokens,
            )
        )

        choice = response.choices[0]
        text = choice.message.content or ""

        if not text.strip():
            raise TruncatedResponseError(
                f"{self.config.model} returned no text (finish_reason={choice.finish_reason})"
            )

        usage = response.usage
        details = getattr(usage, "completion_tokens_details", None) if usage else None

        return Completion(
            text=text,
            provider=self.name,
            model=response.model,
            input_tokens=usage.prompt_tokens if usage else None,
            output_tokens=usage.completion_tokens if usage else None,
            reasoning_tokens=getattr(details, "reasoning_tokens", None),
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


class NovaProvider(OpenAIProvider):
    """Amazon's Nova API, which is OpenAI-protocol-compatible.

    Nova 2 models reason before answering, so the truncation guard inherited
    from `OpenAIProvider` matters here for the same reason it does on Gemini: a
    starved token budget otherwise yields an empty answer rather than an error.
    """

    name = "nova"

    def __init__(self, config: ProviderConfig) -> None:
        super().__init__(
            ProviderConfig(
                provider=config.provider,
                model=config.model,
                api_key=config.api_key,
                base_url=config.base_url or NOVA_BASE_URL,
                region=config.region,
            )
        )

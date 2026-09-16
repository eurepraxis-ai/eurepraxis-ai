"""Google Gemini, via the google-genai SDK."""

from __future__ import annotations

from eurepraxis_research_model import Completion
from google import genai
from google.genai import types

from ..config import ProviderConfig


class GeminiProvider:
    name = "gemini"

    def __init__(self, config: ProviderConfig) -> None:
        self.config = config
        self.client = genai.Client(api_key=config.api_key)

    async def complete(
        self,
        prompt: str,
        *,
        tier: str = "strong",
        system: str | None = None,
        max_tokens: int = 4096,
    ) -> Completion:
        response = await self.client.aio.models.generate_content(
            model=self.config.model,
            contents=prompt,
            config=types.GenerateContentConfig(
                max_output_tokens=max_tokens,
                **({"system_instruction": system} if system else {}),
            ),
        )

        usage = response.usage_metadata
        return Completion(
            text=response.text or "",
            provider=self.name,
            model=self.config.model,
            input_tokens=usage.prompt_token_count if usage else None,
            output_tokens=usage.candidates_token_count if usage else None,
        )

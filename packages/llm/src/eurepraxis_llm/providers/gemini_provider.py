"""Google Gemini, via the google-genai SDK."""

from __future__ import annotations

from eurepraxis_research_model import Completion
from google import genai
from google.genai import types

from ..base import TruncatedResponseError, with_retries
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
        response = await with_retries(lambda: self._generate(prompt, system, max_tokens))

        text = response.text or ""
        usage = response.usage_metadata
        thoughts = getattr(usage, "thoughts_token_count", None) if usage else None

        # Current Gemini models think, and thinking is billed against the same
        # budget as the answer. Too small a budget therefore yields an empty
        # string rather than an error, which downstream would read as a
        # confident "nothing here".
        if not text.strip():
            reason = response.candidates[0].finish_reason if response.candidates else None
            raise TruncatedResponseError(
                f"{self.config.model} returned no text (finish_reason={reason}, "
                f"thinking_tokens={thoughts}); raise max_tokens above the model's "
                f"thinking budget"
            )

        return Completion(
            text=text,
            provider=self.name,
            model=self.config.model,
            input_tokens=usage.prompt_token_count if usage else None,
            output_tokens=usage.candidates_token_count if usage else None,
            reasoning_tokens=thoughts,
        )

    async def _generate(self, prompt: str, system: str | None, max_tokens: int):
        return await self.client.aio.models.generate_content(
            model=self.config.model,
            contents=prompt,
            config=types.GenerateContentConfig(
                max_output_tokens=max_tokens,
                **({"system_instruction": system} if system else {}),
            ),
        )

"""Amazon Nova, through the Bedrock Converse API.

boto3 is synchronous, so calls are moved to a worker thread rather than
blocking the event loop the rest of the pipeline runs on.
"""

from __future__ import annotations

import asyncio
from typing import Any

import boto3
from eurepraxis_research_model import Completion

from ..config import ProviderConfig

DEFAULT_REGION = "us-east-1"


class NovaProvider:
    name = "nova"

    def __init__(self, config: ProviderConfig) -> None:
        self.config = config
        # Credentials come from the ambient AWS chain: env, profile or role.
        self.client = boto3.client(
            "bedrock-runtime",
            region_name=config.region or DEFAULT_REGION,
        )

    async def complete(
        self,
        prompt: str,
        *,
        tier: str = "strong",
        system: str | None = None,
        max_tokens: int = 4096,
    ) -> Completion:
        response = await asyncio.to_thread(self._converse, prompt, system, max_tokens)

        text = "".join(block.get("text", "") for block in response["output"]["message"]["content"])
        usage = response.get("usage", {})

        return Completion(
            text=text,
            provider=self.name,
            model=self.config.model,
            input_tokens=usage.get("inputTokens"),
            output_tokens=usage.get("outputTokens"),
        )

    def _converse(self, prompt: str, system: str | None, max_tokens: int) -> Any:
        return self.client.converse(
            modelId=self.config.model,
            messages=[{"role": "user", "content": [{"text": prompt}]}],
            inferenceConfig={"maxTokens": max_tokens},
            **({"system": [{"text": system}]} if system else {}),
        )

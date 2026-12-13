import json
from typing import Any, Protocol

from openai import OpenAI

from .schemas import DecisionResponse
from .config import LLMSettings


class DecisionMaker(Protocol):
    def make_decision(self, system_prompt: str, decision_input: dict[str, Any]) -> DecisionResponse:
        """Make a decision based on the system prompt and input."""

class OpenAIDecisionMaker:
    def __init__(self, config: LLMSettings, client: OpenAI | None = None) -> None:
        self._config = config
        self._client = client or OpenAI(
            api_key=config.api_key,
            base_url=config.base_url,
            timeout=config.timeout_seconds,
            max_retries=config.max_retries,
        )

    def make_decision(
        self, system_prompt: str, decision_input: dict[str, Any]
    ) -> DecisionResponse:
        response = self._client.chat.completions.parse(
            model=self._config.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(decision_input)},
            ],
            response_format=DecisionResponse,
            temperature=self._config.temperature,
            max_tokens=self._config.max_tokens,
        )
        message = response.choices[0].message

        if message.refusal:
            raise ValueError(f"Model refused decision-making: {message.refusal}")
        if message.parsed is None:
            raise ValueError("No structured decision was returned.")

        return message.parsed

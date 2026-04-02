"""Base agent — thin wrapper around Claude API with structured output.

All agents use this for LLM calls. Handles:
- Prompt loading from versioned files
- Structured output via Pydantic
- Retry on parse failure (different temperature)
- Token usage tracking
"""

import json
import structlog
from pathlib import Path
from typing import TypeVar

import anthropic
from pydantic import BaseModel, ValidationError

from src.config import settings

logger = structlog.get_logger(__name__)

T = TypeVar("T", bound=BaseModel)

PROMPTS_DIR = Path(__file__).parent.parent / "prompts"


class BaseAgent:
    """Base class for all doc agent LLM calls."""

    def __init__(self, model: str | None = None):
        self.client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        self.model = model or settings.anthropic_model_primary

    def load_prompt(self, prompt_path: str) -> str:
        """Load a system prompt from the versioned prompts directory.

        Args:
            prompt_path: Relative path like "doc-generator/v1.md"
        """
        full_path = PROMPTS_DIR / prompt_path
        return full_path.read_text(encoding="utf-8")

    def call(
        self,
        system_prompt: str,
        user_message: str,
        output_schema: type[T],
        max_retries: int = 2,
    ) -> tuple[T, dict]:
        """Call Claude with structured output, validated against Pydantic schema.

        Args:
            system_prompt: System instruction text
            user_message: User message with context
            output_schema: Pydantic model class for output validation
            max_retries: Retries on parse failure (uses different temperature)

        Returns:
            (parsed_output, token_usage_dict)

        Raises:
            ValidationError: If output fails validation after all retries
        """
        temperatures = [0.3, 0.5, 0.7]  # escalate temperature on retry
        last_error = None

        for attempt in range(max_retries + 1):
            temp = temperatures[min(attempt, len(temperatures) - 1)]

            response = self.client.messages.create(
                model=self.model,
                max_tokens=8192,
                temperature=temp,
                system=system_prompt,
                messages=[{"role": "user", "content": user_message}],
            )

            raw_text = response.content[0].text
            token_usage = {
                "model": self.model,
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
                "cost": self._estimate_cost(
                    response.usage.input_tokens,
                    response.usage.output_tokens,
                ),
            }

            try:
                # Extract JSON from response (may be wrapped in markdown code block)
                json_str = self._extract_json(raw_text)
                parsed = json.loads(json_str)
                result = output_schema.model_validate(parsed)

                logger.info(
                    "Agent call succeeded",
                    extra={
                        "model": self.model,
                        "attempt": attempt + 1,
                        "tokens": token_usage,
                    },
                )
                return result, token_usage

            except (json.JSONDecodeError, ValidationError) as e:
                last_error = e
                logger.warning(
                    "Agent output parse failed, retrying",
                    extra={
                        "attempt": attempt + 1,
                        "error": str(e),
                        "temperature": temp,
                    },
                )

        raise last_error

    @staticmethod
    def _extract_json(text: str) -> str:
        """Extract JSON from LLM response, handling markdown code blocks."""
        # Try to find JSON in code block
        if "```json" in text:
            start = text.index("```json") + 7
            end = text.index("```", start)
            return text[start:end].strip()
        if "```" in text:
            start = text.index("```") + 3
            end = text.index("```", start)
            return text[start:end].strip()
        # Assume raw JSON
        return text.strip()

    def _estimate_cost(self, input_tokens: int, output_tokens: int) -> float:
        """Estimate API cost in USD."""
        if "sonnet" in self.model:
            return (input_tokens * 3 / 1_000_000) + (output_tokens * 15 / 1_000_000)
        if "haiku" in self.model:
            return (input_tokens * 0.80 / 1_000_000) + (output_tokens * 4 / 1_000_000)
        return 0.0

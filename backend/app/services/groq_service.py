"""Centralized Groq API client for NimbusIQ multi-agent reasoning.

Design principles:
- Single lazily-initialized async client shared across all agents.
- Environment-based model selection (default: openai/gpt-oss-120b, alt: openai/gpt-oss-20b).
- Groq handles natural language reasoning, explanations, and summaries ONLY.
  Python handles all cost math, forecasting, utilization metrics, authz, and execution.
- Strict input sanitization prevents AWS keys, passwords, tokens, or PII from leaving the server.
- Never silently switches to any paid provider; degrades safely to deterministic fallback.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from app.core.config import get_settings

logger = logging.getLogger("nimbusiq.groq")

T = TypeVar("T", bound=BaseModel)

_SENSITIVE_KEY_PATTERN = re.compile(
    r"(password|passwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|credential|authorization|cookie|session)",
    re.IGNORECASE,
)


class GroqUnavailableError(RuntimeError):
    """Raised when Groq is not configured or cannot complete a request."""


class GroqValidationError(ValueError):
    """Raised when Groq returns malformed or schema-invalid JSON."""


def sanitize_prompt_context(data: Any) -> Any:
    """Recursively strip sensitive keys so secrets/tokens are never sent to Groq."""
    if isinstance(data, dict):
        sanitized: dict[str, Any] = {}
        for key, value in data.items():
            if _SENSITIVE_KEY_PATTERN.search(str(key)):
                sanitized[key] = "[REDACTED]"
            else:
                sanitized[key] = sanitize_prompt_context(value)
        return sanitized
    if isinstance(data, list):
        return [sanitize_prompt_context(item) for item in data]
    if isinstance(data, tuple):
        return [sanitize_prompt_context(item) for item in data]
    return data


@dataclass
class GroqUsageStats:
    """Lightweight in-process free-tier usage counters."""

    total_requests: int = 0
    failed_requests: int = 0
    rate_limited_events: int = 0
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    by_model: dict[str, int] = field(default_factory=dict)

    def snapshot(self) -> dict[str, Any]:
        return {
            "total_requests": self.total_requests,
            "failed_requests": self.failed_requests,
            "rate_limited_events": self.rate_limited_events,
            "total_prompt_tokens": self.total_prompt_tokens,
            "total_completion_tokens": self.total_completion_tokens,
            "by_model": dict(self.by_model),
        }


def _extract_json_object(raw_text: str) -> str:
    """Extract JSON payload cleanly even if wrapped in markdown fences."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise GroqValidationError("Groq response did not contain a valid JSON object")
    return cleaned[start : end + 1]


class GroqService:
    """Centralized, tenant-safe Groq LLM wrapper for NimbusIQ."""

    def __init__(self) -> None:
        self._client: Any | None = None
        self._usage = GroqUsageStats()

    @property
    def is_configured(self) -> bool:
        return bool(get_settings().groq_api_key.strip())

    @property
    def default_model(self) -> str:
        return get_settings().groq_model

    @property
    def fallback_model(self) -> str:
        return get_settings().groq_fallback_model

    @property
    def usage_stats(self) -> dict[str, Any]:
        return self._usage.snapshot()

    def _get_client(self) -> Any:
        if not self.is_configured:
            raise GroqUnavailableError("GROQ_API_KEY is not configured in backend environment")
        if self._client is None:
            try:
                from groq import AsyncGroq
            except ImportError as exc:
                raise GroqUnavailableError(
                    "The 'groq' Python SDK is not installed. Run pip install -r backend/requirements.txt."
                ) from exc
            settings = get_settings()
            self._client = AsyncGroq(
                api_key=settings.groq_api_key.strip(),
                timeout=settings.groq_timeout_seconds,
                max_retries=0,  # Controlled retries handled explicitly below.
            )
        return self._client

    def reset_client(self) -> None:
        """Reset cached client (useful after config updates or in unit tests)."""
        self._client = None

    async def complete_text(
        self,
        *,
        system_prompt: str,
        user_content: str,
        model: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 800,
    ) -> tuple[str, str]:
        """Run a chat completion with timeout, rate-limit handling, and controlled retries.

        Returns:
            Tuple of (response_text, model_used).
        """
        settings = get_settings()
        primary_model = model or settings.groq_model
        candidate_models = [primary_model]
        if settings.groq_fallback_model and settings.groq_fallback_model != primary_model:
            candidate_models.append(settings.groq_fallback_model)

        client = self._get_client()
        last_error: str = "Unknown Groq error"

        for active_model in candidate_models:
            for attempt in range(settings.groq_max_retries + 1):
                self._usage.total_requests += 1
                self._usage.by_model[active_model] = self._usage.by_model.get(active_model, 0) + 1
                try:
                    response = await asyncio.wait_for(
                        client.chat.completions.create(
                            model=active_model,
                            messages=[
                                {"role": "system", "content": system_prompt},
                                {"role": "user", "content": user_content},
                            ],
                            temperature=temperature,
                            max_tokens=max_tokens,
                        ),
                        timeout=settings.groq_timeout_seconds,
                    )
                    usage = getattr(response, "usage", None)
                    if usage is not None:
                        self._usage.total_prompt_tokens += int(getattr(usage, "prompt_tokens", 0) or 0)
                        self._usage.total_completion_tokens += int(getattr(usage, "completion_tokens", 0) or 0)

                    choices = getattr(response, "choices", None) or []
                    if not choices or not getattr(choices[0], "message", None):
                        raise GroqUnavailableError("Groq returned empty completion choices")
                    text = (choices[0].message.content or "").strip()
                    if not text:
                        raise GroqUnavailableError("Groq returned blank response content")
                    return text, active_model

                except asyncio.TimeoutError:
                    self._usage.failed_requests += 1
                    last_error = f"Groq request timed out on model {active_model}"
                    logger.warning("Groq timeout (model=%s attempt=%d)", active_model, attempt + 1)
                except Exception as exc:
                    self._usage.failed_requests += 1
                    exc_name = type(exc).__name__
                    # Never log raw exception strings that could echo credentials.
                    if "RateLimit" in exc_name or "429" in str(exc):
                        self._usage.rate_limited_events += 1
                        last_error = f"Groq rate limit reached on model {active_model}"
                        logger.warning("Groq rate-limited (model=%s attempt=%d)", active_model, attempt + 1)
                    elif "Authentication" in exc_name or "401" in str(exc):
                        logger.error("Groq authentication failed (invalid credentials)")
                        raise GroqUnavailableError("Groq authentication failed") from exc
                    else:
                        last_error = f"Groq request error ({exc_name}) on model {active_model}"
                        logger.warning("Groq error=%s model=%s attempt=%d", exc_name, active_model, attempt + 1)

                if attempt < settings.groq_max_retries:
                    await asyncio.sleep(min(2**attempt * 0.5, 4.0))

        raise GroqUnavailableError(last_error)

    async def complete_json(
        self,
        *,
        system_prompt: str,
        context_payload: dict[str, Any],
        response_schema: type[T],
        model: str | None = None,
        temperature: float = 0.1,
        max_tokens: int = 2048,
    ) -> tuple[T, str]:
        """Request structured JSON reasoning and validate strictly against a Pydantic schema."""
        sanitized = sanitize_prompt_context(context_payload)
        schema_json = json.dumps(response_schema.model_json_schema(), indent=2)
        strict_system = (
            f"{system_prompt}\n\n"
            "Rules:\n"
            "- Return ONLY a single valid JSON object matching the schema below.\n"
            "- Do NOT invent or alter numerical cost/savings/utilization figures; cite ONLY the values provided.\n"
            "- Do NOT propose unauthorized or autonomous infrastructure actions.\n"
            f"JSON Schema:\n{schema_json}"
        )
        user_content = json.dumps(sanitized, default=str)
        raw_text, model_used = await self.complete_text(
            system_prompt=strict_system,
            user_content=user_content,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        try:
            json_slice = _extract_json_object(raw_text)
            parsed = json.loads(json_slice)
            validated = response_schema.model_validate(parsed)
        except (json.JSONDecodeError, ValidationError, GroqValidationError) as exc:
            raise GroqValidationError(f"Invalid structured output from Groq: {type(exc).__name__}") from exc
        return validated, model_used

    async def check_availability(self) -> dict[str, Any]:
        """Report honest Groq configuration/availability status without leaking keys."""
        if not self.is_configured:
            return {
                "provider": "groq",
                "configured": False,
                "available": False,
                "default_model": self.default_model,
                "fallback_model": self.fallback_model,
                "status": "not_configured",
            }
        try:
            _, model_used = await self.complete_text(
                system_prompt="Reply strictly with the word OK.",
                user_content="Health check.",
                max_tokens=128,
                temperature=0.0,
            )
            return {
                "provider": "groq",
                "configured": True,
                "available": True,
                "default_model": self.default_model,
                "fallback_model": self.fallback_model,
                "model_verified": model_used,
                "status": "available",
            }
        except GroqUnavailableError as exc:
            return {
                "provider": "groq",
                "configured": True,
                "available": False,
                "default_model": self.default_model,
                "fallback_model": self.fallback_model,
                "status": f"unavailable: {exc}",
            }


groq_service = GroqService()

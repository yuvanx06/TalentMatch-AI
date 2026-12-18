"""Centralized Groq API client with secure config, retries, and error handling."""

from __future__ import annotations

import json
import logging
import os
import re
import time
from typing import Any

from dotenv import load_dotenv
from groq import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    Groq,
    RateLimitError,
)

load_dotenv()

logger = logging.getLogger("talentmatch.groq")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(handler)
logger.setLevel(logging.INFO)

DEFAULT_GROQ_MODEL = "qwen/qwen3.8-27b"
SUPPORTED_GROQ_MODELS: tuple[str, ...] = (
    "qwen/qwen3.8-27b",
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
)


class GroqClientError(Exception):
    """Base error for Groq API operations."""


class GroqConfigError(GroqClientError):
    """Raised when Groq API key or model configuration is missing or invalid."""


class GroqAuthError(GroqClientError):
    """Raised when Groq rejects the provided API credentials."""


class GroqRateLimitError(GroqClientError):
    """Raised when Groq rate limits persist after bounded retries."""


class GroqResponseError(GroqClientError):
    """Raised when Groq returns malformed JSON or experiences a transport failure."""


def _read_secret_or_env(key: str, default: str = "") -> str:
    """Safely read a config value from Streamlit secrets first, then environment variables."""
    try:
        import streamlit as st

        if hasattr(st, "secrets") and key in st.secrets:
            val = str(st.secrets[key]).strip()
            if val:
                return val
    except Exception:
        pass
    return os.getenv(key, default).strip()


def get_groq_config() -> dict[str, Any]:
    """Return non-sensitive Groq configuration status for UI and runtime checks."""
    load_dotenv(override=False)
    api_key = _read_secret_or_env("GROQ_API_KEY")
    model = _read_secret_or_env("GROQ_MODEL", DEFAULT_GROQ_MODEL) or DEFAULT_GROQ_MODEL
    is_placeholder = api_key in ("", "your_groq_api_key_here", "REPLACE_ME")
    configured = bool(api_key) and not is_placeholder
    masked_hint = ""
    if configured and len(api_key) >= 8:
        masked_hint = f"{api_key[:4]}...{api_key[-4:]}"
    elif configured:
        masked_hint = "****"

    return {
        "configured": configured,
        "model": model,
        "masked_key": masked_hint,
        "api_key": api_key if configured else "",
    }


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse a JSON object from model output, stripping optional markdown fences."""
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if not match:
            raise GroqResponseError("Groq returned non-JSON output that could not be parsed.")
        try:
            parsed = json.loads(match.group(0))
        except json.JSONDecodeError as exc:
            raise GroqResponseError(f"Groq returned invalid JSON: {exc}") from exc

    if not isinstance(parsed, dict):
        raise GroqResponseError("Groq JSON response must be a JSON object.")
    return parsed


class GroqClient:
    """Wrapper around the official Groq Python SDK with bounded retries and safe logging."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float = 30.0,
        max_retries: int = 4,
        base_backoff: float = 2.0,
        sdk_client: Any | None = None,
    ) -> None:
        cfg = get_groq_config()
        resolved_key = (api_key if api_key is not None else cfg["api_key"]).strip()
        if not resolved_key or resolved_key == "your_groq_api_key_here":
            raise GroqConfigError(
                "GROQ_API_KEY is not configured. Add it to .env or Streamlit Secrets to enable AI operations."
            )

        self.model = (model or cfg["model"] or DEFAULT_GROQ_MODEL).strip()
        self.timeout = float(timeout)
        self.max_retries = int(max_retries)
        self.base_backoff = float(base_backoff)
        self._client = sdk_client or Groq(
            api_key=resolved_key,
            timeout=self.timeout,
            max_retries=0,
        )

    def chat_json(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
        max_tokens: int = 1200,
    ) -> dict[str, Any]:
        """Send a deterministic chat completion request and return parsed JSON."""
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            start_ts = time.perf_counter()
            try:
                response = self._client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    temperature=temperature,
                    max_tokens=max_tokens,
                    response_format={"type": "json_object"},
                )
                elapsed = time.perf_counter() - start_ts
                content = response.choices[0].message.content or ""
                parsed = _extract_json_object(content)
                logger.info(
                    "Groq request succeeded model=%s latency=%.2fs attempt=%d",
                    self.model,
                    elapsed,
                    attempt + 1,
                )
                return parsed

            except AuthenticationError as exc:
                logger.error("Groq authentication failed for model=%s", self.model)
                raise GroqAuthError(
                    "Groq authentication failed. Verify that your GROQ_API_KEY is valid and active."
                ) from exc

            except RateLimitError as exc:
                last_error = exc
                logger.warning(
                    "Groq rate limit hit model=%s attempt=%d/%d",
                    self.model,
                    attempt + 1,
                    self.max_retries + 1,
                )
                if attempt < self.max_retries:
                    wait_sec = self.base_backoff * (2**attempt)
                    try:
                        headers = getattr(getattr(exc, "response", None), "headers", None) or {}
                        retry_after = headers.get("retry-after")
                        if retry_after is not None:
                            wait_sec = max(wait_sec, min(float(retry_after) + 0.5, 30.0))
                    except (TypeError, ValueError):
                        pass
                    time.sleep(wait_sec)
                    continue
                raise GroqRateLimitError(
                    "Groq API rate limit exceeded after multiple retries. Please wait briefly and retry."
                ) from exc

            except (APITimeoutError, APIConnectionError) as exc:
                last_error = exc
                logger.warning(
                    "Groq transient transport error (%s) model=%s attempt=%d/%d",
                    type(exc).__name__,
                    self.model,
                    attempt + 1,
                    self.max_retries + 1,
                )
                if attempt < self.max_retries:
                    time.sleep(self.base_backoff * (2**attempt))
                    continue
                raise GroqResponseError(
                    f"Groq API connection/timeout error after retries: {type(exc).__name__}"
                ) from exc

            except APIStatusError as exc:
                status_code = getattr(exc, "status_code", 0)
                if status_code == 401:
                    raise GroqAuthError(
                        "Groq authentication failed (HTTP 401). Please verify GROQ_API_KEY."
                    ) from exc
                if status_code == 429:
                    last_error = exc
                    if attempt < self.max_retries:
                        time.sleep(self.base_backoff * (2**attempt))
                        continue
                    raise GroqRateLimitError(
                        "Groq API rate limit exceeded (HTTP 429) after retries."
                    ) from exc
                if status_code >= 500 and attempt < self.max_retries:
                    last_error = exc
                    time.sleep(self.base_backoff * (2**attempt))
                    continue
                raise GroqResponseError(
                    f"Groq API returned HTTP {status_code}: {getattr(exc, 'message', str(exc))}"
                ) from exc

            except GroqResponseError:
                raise

            except Exception as exc:
                raise GroqResponseError(f"Unexpected Groq client failure: {exc}") from exc

        raise GroqResponseError(f"Groq request failed: {last_error}")

    def test_connection(self) -> tuple[bool, str]:
        """Verify live connectivity and credentials with a minimal JSON ping."""
        try:
            payload = self.chat_json(
                system_prompt="Return only valid JSON.",
                user_prompt='Respond with {"status": "ok"}',
                temperature=0.0,
                max_tokens=500,
            )
            if str(payload.get("status", "")).lower() == "ok":
                return True, f"Connected to Groq using model '{self.model}'."
            return True, f"Connected to Groq ({self.model}); received valid JSON response."
        except GroqClientError as exc:
            return False, str(exc)

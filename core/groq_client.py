"""Centralized Groq API client with rate-limit scheduling, retries, and safe logging."""

from __future__ import annotations

import json
import logging
import os
import re
import time
from typing import Any, Callable

from dotenv import load_dotenv
from groq import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    Groq,
    RateLimitError,
)

from core.rate_limiter import (
    GroqDailyQuotaError,
    GroqRateLimitScheduler,
    RateLimitSnapshot,
    is_daily_quota_message,
)

load_dotenv()

logger = logging.getLogger("talentmatch.groq")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    logger.addHandler(handler)
logger.setLevel(logging.INFO)

DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"
SUPPORTED_GROQ_MODELS: tuple[str, ...] = (
    "openai/gpt-oss-20b",
    "openai/gpt-oss-120b",
    "qwen/qwen3.8-27b",
    "allam-2-7b",
)

_REASONING_MODEL_PREFIXES = ("openai/gpt-oss", "qwen/")


class GroqClientError(Exception):
    """Base error for Groq API operations."""


class GroqConfigError(GroqClientError):
    """Raised when Groq API key or model configuration is missing or invalid."""


class GroqAuthError(GroqClientError):
    """Raised when Groq rejects the provided API credentials."""


class GroqRateLimitError(GroqClientError):
    """Raised when Groq short-window rate limits persist after bounded retries."""


class GroqQuotaExhaustedError(GroqClientError):
    """Raised when Groq daily RPD/TPD quota is exhausted (stops retries immediately)."""

    def __init__(self, message: str, reset_display: str = "", reset_seconds: float | None = None) -> None:
        super().__init__(message)
        self.reset_display = reset_display
        self.reset_seconds = reset_seconds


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
    """Wrapper around the official Groq SDK with rate-limit scheduling and safe logging."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float = 30.0,
        max_retries: int = 3,
        base_backoff: float = 2.0,
        sdk_client: Any | None = None,
        scheduler: GroqRateLimitScheduler | None = None,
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
        self._is_real_sdk = sdk_client is None
        self._client = sdk_client or Groq(
            api_key=resolved_key,
            timeout=self.timeout,
            max_retries=0,
        )
        self.scheduler = scheduler or GroqRateLimitScheduler()
        self.last_call_metrics: dict[str, Any] = {}

    @property
    def rate_limit_snapshot(self) -> RateLimitSnapshot:
        return self.scheduler.snapshot

    def _supports_reasoning_effort(self) -> bool:
        return self.model.startswith(_REASONING_MODEL_PREFIXES)

    def _invoke_completion(
        self,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
        use_reasoning_low: bool,
    ) -> tuple[Any, Any | None]:
        """Call Groq SDK capturing raw HTTP headers when using the real Groq client."""
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
        }
        if use_reasoning_low and self._is_real_sdk and self._supports_reasoning_effort():
            kwargs["reasoning_effort"] = "low"

        if self._is_real_sdk and isinstance(self._client, Groq):
            raw = self._client.chat.completions.with_raw_response.create(**kwargs)
            return raw.parse(), raw.headers

        resp = self._client.chat.completions.create(**kwargs)
        return resp, getattr(resp, "headers", None)

    def chat_json(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
        max_tokens: int = 800,
        estimated_tokens: int = 950,
        wait_callback: Callable[[str, float], None] | None = None,
    ) -> dict[str, Any]:
        """Send a deterministic chat completion request with quota-aware scheduling."""
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        use_reasoning_low = True
        last_error: Exception | None = None

        try:
            self.scheduler.check_and_wait_before_request(
                estimated_tokens=estimated_tokens,
                wait_callback=wait_callback,
            )
        except GroqDailyQuotaError as exc:
            raise GroqQuotaExhaustedError(
                str(exc),
                reset_display=exc.reset_display,
                reset_seconds=exc.reset_seconds,
            ) from exc

        for attempt in range(self.max_retries + 1):
            start_ts = time.perf_counter()
            try:
                response, headers = self._invoke_completion(
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    use_reasoning_low=use_reasoning_low,
                )
                elapsed = time.perf_counter() - start_ts
                usage = getattr(response, "usage", None)
                snap = self.scheduler.update_from_response(headers, usage)

                content = response.choices[0].message.content or ""
                parsed = _extract_json_object(content)
                self.last_call_metrics = {
                    "model": self.model,
                    "latency_sec": round(elapsed, 3),
                    "prompt_tokens": snap.last_prompt_tokens,
                    "completion_tokens": snap.last_completion_tokens,
                    "total_tokens": snap.last_total_tokens,
                    "attempts": attempt + 1,
                }
                logger.info(
                    "Groq request succeeded model=%s latency=%.2fs tokens=%d attempt=%d",
                    self.model,
                    elapsed,
                    snap.last_total_tokens,
                    attempt + 1,
                )
                return parsed

            except BadRequestError as exc:
                err_msg = str(exc)
                if use_reasoning_low and "reasoning_effort" in err_msg.lower():
                    use_reasoning_low = False
                    continue
                raise GroqResponseError(f"Groq rejected request (HTTP 400): {err_msg}") from exc

            except AuthenticationError as exc:
                logger.error("Groq authentication failed for model=%s", self.model)
                raise GroqAuthError(
                    "Groq authentication failed. Verify that your GROQ_API_KEY is valid and active."
                ) from exc

            except RateLimitError as exc:
                last_error = exc
                self.scheduler.snapshot.rate_limit_hits += 1
                err_msg = str(exc)
                headers = getattr(getattr(exc, "response", None), "headers", None)
                if headers:
                    self.scheduler.update_from_response(headers, None)

                is_daily, reset_str = is_daily_quota_message(err_msg)
                if is_daily:
                    reset_disp = reset_str or self.scheduler.snapshot.reset_requests_raw or "later today"
                    raise GroqQuotaExhaustedError(
                        f"Daily Groq quota reached for '{self.model}'. Try again in {reset_disp}, "
                        "or switch to another model in Settings.",
                        reset_display=reset_disp,
                        reset_seconds=self.scheduler.snapshot.reset_requests_sec,
                    ) from exc

                logger.warning(
                    "Groq rate limit hit model=%s attempt=%d/%d",
                    self.model,
                    attempt + 1,
                    self.max_retries + 1,
                )
                if attempt < self.max_retries:
                    retry_after = dict(headers).get("retry-after") if headers else None
                    wait_sec = self.scheduler.compute_retry_wait(
                        attempt=attempt,
                        base_backoff=self.base_backoff,
                        retry_after_header=retry_after,
                    )
                    self.scheduler.snapshot.retries_performed += 1
                    if wait_callback:
                        wait_callback(
                            f"Rate limit reached; pausing {wait_sec:.1f}s before retry ({attempt + 1}/{self.max_retries})",
                            wait_sec,
                        )
                    time.sleep(wait_sec)
                    continue
                raise GroqRateLimitError(
                    "Groq API rate limit exceeded after bounded retries. Pending candidates were preserved so you can resume."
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
                    wait_sec = self.scheduler.compute_retry_wait(attempt, self.base_backoff)
                    self.scheduler.snapshot.retries_performed += 1
                    time.sleep(wait_sec)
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
                    self.scheduler.snapshot.rate_limit_hits += 1
                    is_daily, reset_str = is_daily_quota_message(str(exc))
                    if is_daily:
                        raise GroqQuotaExhaustedError(
                            f"Daily Groq quota reached for '{self.model}'. Try again in {reset_str or 'later today'}.",
                            reset_display=reset_str,
                        ) from exc
                    if attempt < self.max_retries:
                        headers = getattr(getattr(exc, "response", None), "headers", None)
                        retry_after = dict(headers).get("retry-after") if headers else None
                        wait_sec = self.scheduler.compute_retry_wait(attempt, self.base_backoff, retry_after)
                        self.scheduler.snapshot.retries_performed += 1
                        time.sleep(wait_sec)
                        continue
                    raise GroqRateLimitError(
                        "Groq API rate limit exceeded (HTTP 429) after retries."
                    ) from exc
                if status_code >= 500 and attempt < self.max_retries:
                    wait_sec = self.scheduler.compute_retry_wait(attempt, self.base_backoff)
                    self.scheduler.snapshot.retries_performed += 1
                    time.sleep(wait_sec)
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
                max_tokens=250,
                estimated_tokens=180,
            )
            if str(payload.get("status", "")).lower() == "ok":
                return True, f"Connected to Groq using model '{self.model}'."
            return True, f"Connected to Groq ({self.model}); received valid JSON response."
        except GroqClientError as exc:
            return False, str(exc)

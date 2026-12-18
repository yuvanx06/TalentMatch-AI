"""Centralized Groq rate-limit-aware request scheduler and quota tracker."""

from __future__ import annotations

import random
import re
import time
from dataclasses import dataclass
from typing import Any, Callable


class GroqDailyQuotaError(Exception):
    """Raised when daily requests-per-day (RPD) or tokens-per-day (TPD) quota is exhausted."""

    def __init__(self, message: str, reset_display: str = "", reset_seconds: float | None = None) -> None:
        super().__init__(message)
        self.reset_display = reset_display
        self.reset_seconds = reset_seconds


def parse_groq_duration(value: str | None) -> float | None:
    """Parse Groq reset duration strings like '14m24s', '1h2m3s', '9.165s', '500ms' into seconds."""
    if not value:
        return None
    text = str(value).strip().lower()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        pass

    total_seconds = 0.0
    matched = False
    for amount, unit in re.findall(r"(\d+(?:\.\d+)?)\s*(ms|h|m|s)", text):
        matched = True
        num = float(amount)
        if unit == "h":
            total_seconds += num * 3600.0
        elif unit == "m":
            total_seconds += num * 60.0
        elif unit == "s":
            total_seconds += num
        elif unit == "ms":
            total_seconds += num / 1000.0

    return total_seconds if matched else None


@dataclass
class RateLimitSnapshot:
    """Latest observed Groq quota headers and cumulative telemetry."""

    limit_requests: int | None = None
    remaining_requests: int | None = None
    reset_requests_raw: str = ""
    reset_requests_sec: float | None = None

    limit_tokens: int | None = None
    remaining_tokens: int | None = None
    reset_tokens_raw: str = ""
    reset_tokens_sec: float | None = None

    last_prompt_tokens: int = 0
    last_completion_tokens: int = 0
    last_total_tokens: int = 0

    total_requests: int = 0
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    total_tokens: int = 0
    rate_limit_hits: int = 0
    retries_performed: int = 0
    last_updated_ts: float = 0.0


def is_daily_quota_message(message: str) -> tuple[bool, str]:
    """Detect whether a 429 error message indicates daily RPD or TPD exhaustion."""
    lower = (message or "").lower()
    is_daily = any(
        marker in lower
        for marker in (
            "requests per day",
            "(rpd)",
            "tokens per day",
            "(tpd)",
            "daily limit",
        )
    )
    reset_match = re.search(r"try again in\s+([0-9hms\.]+)", lower)
    reset_str = reset_match.group(1) if reset_match else ""
    return is_daily, reset_str


class GroqRateLimitScheduler:
    """Tracks Groq RPM/TPM/RPD headers and schedules requests proactively without bursts."""

    def __init__(self, max_auto_wait_sec: float = 65.0) -> None:
        self.snapshot = RateLimitSnapshot()
        self.max_auto_wait_sec = float(max_auto_wait_sec)

    def update_from_response(self, headers: Any | None, usage: Any | None) -> RateLimitSnapshot:
        """Update tracked rate-limit headers and token usage after an API response."""
        snap = self.snapshot
        snap.total_requests += 1
        snap.last_updated_ts = time.time()

        if headers:
            lower_headers = {str(k).lower(): str(v) for k, v in dict(headers).items()}
            if "x-ratelimit-limit-requests" in lower_headers:
                snap.limit_requests = int(float(lower_headers["x-ratelimit-limit-requests"]))
            if "x-ratelimit-remaining-requests" in lower_headers:
                snap.remaining_requests = int(float(lower_headers["x-ratelimit-remaining-requests"]))
            if "x-ratelimit-reset-requests" in lower_headers:
                raw_r = lower_headers["x-ratelimit-reset-requests"]
                snap.reset_requests_raw = raw_r
                snap.reset_requests_sec = parse_groq_duration(raw_r)

            if "x-ratelimit-limit-tokens" in lower_headers:
                snap.limit_tokens = int(float(lower_headers["x-ratelimit-limit-tokens"]))
            if "x-ratelimit-remaining-tokens" in lower_headers:
                snap.remaining_tokens = int(float(lower_headers["x-ratelimit-remaining-tokens"]))
            if "x-ratelimit-reset-tokens" in lower_headers:
                raw_t = lower_headers["x-ratelimit-reset-tokens"]
                snap.reset_tokens_raw = raw_t
                snap.reset_tokens_sec = parse_groq_duration(raw_t)

        if usage is not None:
            p_tok = int(getattr(usage, "prompt_tokens", 0) or 0)
            c_tok = int(getattr(usage, "completion_tokens", 0) or 0)
            t_tok = int(getattr(usage, "total_tokens", p_tok + c_tok) or (p_tok + c_tok))
            snap.last_prompt_tokens = p_tok
            snap.last_completion_tokens = c_tok
            snap.last_total_tokens = t_tok
            snap.total_prompt_tokens += p_tok
            snap.total_completion_tokens += c_tok
            snap.total_tokens += t_tok

        return snap

    def check_and_wait_before_request(
        self,
        estimated_tokens: int = 900,
        wait_callback: Callable[[str, float], None] | None = None,
    ) -> float:
        """Proactively wait for TPM reset if remaining tokens are below the next call estimate."""
        snap = self.snapshot

        # Stop immediately if daily request quota is already 0
        if snap.remaining_requests is not None and snap.remaining_requests <= 0:
            reset_disp = snap.reset_requests_raw or "later today"
            raise GroqDailyQuotaError(
                f"Daily Groq request quota (RPD) exhausted (0/{snap.limit_requests or '?'} remaining). "
                f"Next slot resets in {reset_disp}.",
                reset_display=reset_disp,
                reset_seconds=snap.reset_requests_sec,
            )

        # Wait proactively if remaining TPM tokens are insufficient for next request
        if (
            snap.remaining_tokens is not None
            and snap.remaining_tokens < estimated_tokens
            and snap.reset_tokens_sec is not None
            and snap.last_updated_ts > 0
        ):
            elapsed_since = time.time() - snap.last_updated_ts
            needed_wait = max(0.0, snap.reset_tokens_sec - elapsed_since + 0.3)
            if needed_wait > 0.05:
                capped_wait = min(needed_wait, self.max_auto_wait_sec)
                if wait_callback:
                    wait_callback(
                        f"Waiting {capped_wait:.1f}s for Groq TPM quota refresh "
                        f"({snap.remaining_tokens}/{snap.limit_tokens or '?'} tokens left)",
                        capped_wait,
                    )
                time.sleep(capped_wait)
                # After sleeping past reset, optimistically clear stale low remaining_tokens
                if snap.limit_tokens is not None:
                    snap.remaining_tokens = snap.limit_tokens
                return capped_wait
        return 0.0

    def compute_retry_wait(
        self,
        attempt: int,
        base_backoff: float,
        retry_after_header: str | None = None,
        jitter_range: tuple[float, float] = (0.15, 0.75),
    ) -> float:
        """Compute bounded exponential backoff with jitter, honoring Retry-After."""
        backoff = base_backoff * (2**attempt) + random.uniform(*jitter_range)
        if retry_after_header:
            parsed = parse_groq_duration(retry_after_header)
            if parsed is not None:
                backoff = max(backoff, parsed + 0.35)
        return min(backoff, self.max_auto_wait_sec)

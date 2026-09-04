"""
Crew kickoff helpers — rate-limit retry for Gemini free tier.
"""
import re
import time
from typing import Any


def kickoff_with_retry(crew: Any, max_retries: int = 3) -> Any:
    """
    Run crew.kickoff() with exponential backoff on Gemini 429 errors.
    """
    last_error: Exception | None = None
    for attempt in range(max_retries):
        try:
            return crew.kickoff()
        except Exception as e:
            last_error = e
            err = str(e)
            if _is_rate_limit_error(err) and attempt < max_retries - 1:
                wait = _parse_retry_seconds(err) or (45 * (attempt + 1))
                time.sleep(min(wait, 120))
                continue
            raise
    if last_error:
        raise last_error
    raise RuntimeError("kickoff_with_retry failed without exception")


def _is_rate_limit_error(message: str) -> bool:
    lower = message.lower()
    return "429" in message or "resource_exhausted" in lower or "quota exceeded" in lower


def _parse_retry_seconds(message: str) -> int | None:
    m = re.search(r"retry in (\d+(?:\.\d+)?)s", message, re.I)
    if m:
        return int(float(m.group(1))) + 5
    m = re.search(r'"retryDelay":\s*"(\d+)s"', message)
    if m:
        return int(m.group(1)) + 5
    return None

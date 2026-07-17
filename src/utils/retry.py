"""Retry utility with exponential backoff and jitter for AWS Cost Guardian."""

import functools
import logging
import random
import time
from typing import Any, Callable


def with_retry(
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 30.0,
    exceptions: tuple = (Exception,),
    logger: logging.Logger | None = None,
) -> Callable:
    """Decorator that retries a function with exponential backoff and jitter.

    Args:
        max_retries: Maximum number of retry attempts after the initial call.
        base_delay: Base delay in seconds for exponential backoff calculation.
        max_delay: Maximum delay cap in seconds.
        exceptions: Tuple of exception types to catch and retry on.
        logger: Optional logger instance for logging retry attempts.

    Returns:
        A decorator that wraps the target function with retry logic.

    The delay is calculated as: min(base_delay * 2^attempt + random_jitter, max_delay)
    where jitter is a random float between 0 and 1.

    If all retries are exhausted, the last exception is re-raised.
    Only catches specified exceptions (defaults to Exception), never BaseException
    like KeyboardInterrupt or SystemExit.
    """

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            last_exception: Exception | None = None

            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as exc:
                    last_exception = exc

                    if attempt < max_retries:
                        jitter = random.random()
                        delay = min(base_delay * (2**attempt) + jitter, max_delay)

                        if logger:
                            logger.warning(
                                "Retry attempt %d/%d for %s after error: %s. "
                                "Waiting %.2f seconds.",
                                attempt + 1,
                                max_retries,
                                func.__name__,
                                str(exc),
                                delay,
                            )

                        time.sleep(delay)

            # All retries exhausted, re-raise the last exception
            raise last_exception  # type: ignore[misc]

        return wrapper

    return decorator

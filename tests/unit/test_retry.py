"""Unit tests for the retry utility with exponential backoff."""

import logging
from unittest.mock import MagicMock, patch

import pytest

from src.utils.retry import with_retry


class TestWithRetry:
    """Tests for the with_retry decorator."""

    def test_successful_call_no_retry(self):
        """Function that succeeds on first call should not retry."""
        mock_func = MagicMock(return_value="success")

        @with_retry(max_retries=3)
        def my_func():
            return mock_func()

        result = my_func()
        assert result == "success"
        assert mock_func.call_count == 1

    @patch("src.utils.retry.time.sleep")
    def test_retries_on_exception_then_succeeds(self, mock_sleep):
        """Function that fails then succeeds should retry and return result."""
        call_count = 0

        @with_retry(max_retries=3, base_delay=1.0)
        def my_func():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ValueError("temporary failure")
            return "success"

        result = my_func()
        assert result == "success"
        assert call_count == 3
        assert mock_sleep.call_count == 2

    @patch("src.utils.retry.time.sleep")
    def test_raises_after_all_retries_exhausted(self, mock_sleep):
        """Function that always fails should raise after max_retries + 1 attempts."""

        @with_retry(max_retries=2, base_delay=0.1)
        def my_func():
            raise RuntimeError("persistent failure")

        with pytest.raises(RuntimeError, match="persistent failure"):
            my_func()

        # Initial call + 2 retries = 3 total calls, 2 sleeps
        assert mock_sleep.call_count == 2

    @patch("src.utils.retry.time.sleep")
    def test_only_catches_specified_exceptions(self, mock_sleep):
        """Decorator should only catch exceptions in the exceptions tuple."""

        @with_retry(max_retries=3, exceptions=(ValueError,))
        def my_func():
            raise TypeError("not caught")

        with pytest.raises(TypeError, match="not caught"):
            my_func()

        # Should not retry since TypeError is not in the exceptions tuple
        assert mock_sleep.call_count == 0

    def test_does_not_catch_keyboard_interrupt(self):
        """KeyboardInterrupt (BaseException) should not be caught."""

        @with_retry(max_retries=3)
        def my_func():
            raise KeyboardInterrupt()

        with pytest.raises(KeyboardInterrupt):
            my_func()

    def test_does_not_catch_system_exit(self):
        """SystemExit (BaseException) should not be caught."""

        @with_retry(max_retries=3)
        def my_func():
            raise SystemExit(1)

        with pytest.raises(SystemExit):
            my_func()

    @patch("src.utils.retry.time.sleep")
    def test_exponential_backoff_delay(self, mock_sleep):
        """Delay should increase exponentially with each retry."""

        @with_retry(max_retries=3, base_delay=1.0, max_delay=30.0)
        def my_func():
            raise ValueError("fail")

        with pytest.raises(ValueError):
            my_func()

        # Check that delays are increasing (accounting for jitter 0-1)
        delays = [call.args[0] for call in mock_sleep.call_args_list]
        assert len(delays) == 3

        # base_delay * 2^0 + jitter = 1.0 + [0,1) -> [1.0, 2.0)
        assert 1.0 <= delays[0] < 2.0
        # base_delay * 2^1 + jitter = 2.0 + [0,1) -> [2.0, 3.0)
        assert 2.0 <= delays[1] < 3.0
        # base_delay * 2^2 + jitter = 4.0 + [0,1) -> [4.0, 5.0)
        assert 4.0 <= delays[2] < 5.0

    @patch("src.utils.retry.time.sleep")
    def test_max_delay_cap(self, mock_sleep):
        """Delay should never exceed max_delay."""

        @with_retry(max_retries=5, base_delay=10.0, max_delay=15.0)
        def my_func():
            raise ValueError("fail")

        with pytest.raises(ValueError):
            my_func()

        delays = [call.args[0] for call in mock_sleep.call_args_list]
        for delay in delays:
            assert delay <= 15.0

    @patch("src.utils.retry.time.sleep")
    def test_logger_called_on_retry(self, mock_sleep):
        """Logger should be called with warning on each retry attempt."""
        mock_logger = MagicMock(spec=logging.Logger)

        @with_retry(max_retries=2, base_delay=0.1, logger=mock_logger)
        def my_func():
            raise ValueError("oops")

        with pytest.raises(ValueError):
            my_func()

        assert mock_logger.warning.call_count == 2

    @patch("src.utils.retry.time.sleep")
    def test_no_logger_no_error(self, mock_sleep):
        """When no logger is provided, retries should still work without error."""

        @with_retry(max_retries=1, base_delay=0.1)
        def my_func():
            raise ValueError("fail")

        with pytest.raises(ValueError):
            my_func()

    def test_preserves_function_metadata(self):
        """Decorator should preserve the wrapped function's name and docstring."""

        @with_retry()
        def my_documented_func():
            """This is a docstring."""
            pass

        assert my_documented_func.__name__ == "my_documented_func"
        assert my_documented_func.__doc__ == "This is a docstring."

    @patch("src.utils.retry.time.sleep")
    def test_zero_retries_raises_immediately(self, mock_sleep):
        """With max_retries=0, function should not retry at all."""

        @with_retry(max_retries=0)
        def my_func():
            raise ValueError("immediate failure")

        with pytest.raises(ValueError, match="immediate failure"):
            my_func()

        assert mock_sleep.call_count == 0

    @patch("src.utils.retry.time.sleep")
    def test_passes_arguments_to_wrapped_function(self, mock_sleep):
        """Decorator should pass args and kwargs to the wrapped function."""

        @with_retry(max_retries=1, base_delay=0.1)
        def my_func(a, b, c=None):
            return (a, b, c)

        result = my_func(1, 2, c="three")
        assert result == (1, 2, "three")

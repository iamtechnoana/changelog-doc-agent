"""Tests for custom exception hierarchy."""

from src.exceptions import CriticalError, PermanentError, RetryableError


class TestExceptionHierarchy:
    def test_retryable_is_exception(self):
        assert issubclass(RetryableError, Exception)

    def test_permanent_is_exception(self):
        assert issubclass(PermanentError, Exception)

    def test_critical_is_exception(self):
        assert issubclass(CriticalError, Exception)

    def test_retryable_carries_message(self):
        err = RetryableError("Claude API timeout")
        assert str(err) == "Claude API timeout"

    def test_permanent_carries_message(self):
        err = PermanentError("Validation failed: missing title")
        assert "Validation failed" in str(err)

    def test_critical_carries_message(self):
        err = CriticalError("DB connection lost")
        assert "DB connection" in str(err)

    def test_exceptions_are_distinct(self):
        """Each error type should be catchable independently."""
        try:
            raise RetryableError("test")
        except PermanentError:
            assert False, "RetryableError should not be caught by PermanentError"
        except RetryableError:
            pass

    def test_all_catchable_as_exception(self):
        """All custom errors should be catchable as generic Exception."""
        for exc_class in (RetryableError, PermanentError, CriticalError):
            try:
                raise exc_class("test")
            except Exception:
                pass

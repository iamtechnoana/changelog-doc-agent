"""Unit tests for pipeline helper functions — pure logic, no API calls.

Tests _format_issue_context, _build_doc_generation_prompt, _call_claude_safe
error categorization, and _fetch_linear_issue error mapping.
"""

from unittest.mock import MagicMock

import httpx
import pytest
from pydantic import ValidationError

from src.exceptions import CriticalError, PermanentError, RetryableError
from src.schemas.models import FeatureSummary
from tests.factories import LinearIssueFactory


class TestFormatIssueContext:
    def _call(self, issue):
        from src.pipelines.doc_generate import _format_issue_context
        return _format_issue_context(issue)

    def test_standard_issue(self):
        issue = LinearIssueFactory()
        result = self._call(issue)
        assert issue["identifier"] in result
        assert issue["title"] in result
        assert issue["description"] in result

    def test_empty_description(self):
        issue = LinearIssueFactory(empty_description=True)
        result = self._call(issue)
        # Empty string is still returned by get() — description section is empty
        assert "Description:" in result

    def test_with_comments(self):
        issue = LinearIssueFactory()
        result = self._call(issue)
        assert "Comments:" in result

    def test_no_comments(self):
        issue = LinearIssueFactory(minimal=True)
        result = self._call(issue)
        assert "Comments:" not in result

    def test_project_and_team(self):
        issue = LinearIssueFactory()
        result = self._call(issue)
        assert "Project:" in result
        assert "Team:" in result


class TestBuildDocGenerationPrompt:
    def _call(self, **kwargs):
        from src.pipelines.doc_generate import _build_doc_generation_prompt
        return _build_doc_generation_prompt(**kwargs)

    def _make_summary(self, **overrides):
        defaults = {
            "feature_name": "Bulk Price Update",
            "description": "Update prices for multiple products",
            "user_benefit": "Saves time",
            "affected_module": "pricing",
            "linear_issue_id": "RG-100",
        }
        defaults.update(overrides)
        return FeatureSummary(**defaults)

    def test_includes_feature_info(self):
        summary = self._make_summary()
        result = self._call(feature_summary=summary, rag_context="")
        assert "Bulk Price Update" in result
        assert "pricing" in result
        assert "RG-100" in result

    def test_with_rag_context(self):
        summary = self._make_summary()
        result = self._call(feature_summary=summary, rag_context="Existing pricing docs here")
        assert "Existing pricing docs here" in result
        assert "No related documentation found" not in result

    def test_without_rag_context(self):
        summary = self._make_summary()
        result = self._call(feature_summary=summary, rag_context="")
        assert "No related documentation found" in result

    def test_with_code_context(self):
        summary = self._make_summary()
        result = self._call(feature_summary=summary, rag_context="", code_context="diff here")
        assert "## Code Changes" in result
        assert "diff here" in result

    def test_with_prerequisites(self):
        summary = self._make_summary(prerequisites=["Workbook setup", "Pricing columns"])
        result = self._call(feature_summary=summary, rag_context="")
        assert "Workbook setup" in result

    def test_with_related_features(self):
        summary = self._make_summary(related_features=["Single price edit"])
        result = self._call(feature_summary=summary, rag_context="")
        assert "Single price edit" in result


class TestCallClaudeSafeErrorCategorization:
    """Test that _call_claude_safe maps exceptions to correct error types."""

    def _call(self, agent, **kwargs):
        from src.pipelines.doc_generate import _call_claude_safe
        return _call_claude_safe(agent, **kwargs)

    def test_timeout_raises_retryable(self):
        agent = MagicMock()
        agent.call.side_effect = Exception("Connection timed out")
        with pytest.raises(RetryableError, match="timeout"):
            self._call(agent, system_prompt="x", user_message="y",
                       output_schema=FeatureSummary, context="test")

    def test_overloaded_raises_retryable(self):
        agent = MagicMock()
        agent.call.side_effect = Exception("529 overloaded")
        with pytest.raises(RetryableError, match="overloaded"):
            self._call(agent, system_prompt="x", user_message="y",
                       output_schema=FeatureSummary, context="test")

    def test_rate_limit_raises_retryable(self):
        agent = MagicMock()
        agent.call.side_effect = Exception("429 rate limit exceeded")
        with pytest.raises(RetryableError, match="rate limited"):
            self._call(agent, system_prompt="x", user_message="y",
                       output_schema=FeatureSummary, context="test")

    def test_server_error_raises_retryable(self):
        agent = MagicMock()
        agent.call.side_effect = Exception("500 internal server error")
        with pytest.raises(RetryableError, match="server error"):
            self._call(agent, system_prompt="x", user_message="y",
                       output_schema=FeatureSummary, context="test")

    def test_auth_failure_raises_critical(self):
        agent = MagicMock()
        agent.call.side_effect = Exception("401 authentication failed")
        with pytest.raises(CriticalError, match="auth failure"):
            self._call(agent, system_prompt="x", user_message="y",
                       output_schema=FeatureSummary, context="test")

    def test_validation_error_raises_permanent(self):
        agent = MagicMock()
        agent.call.side_effect = ValidationError.from_exception_data(
            title="FeatureSummary",
            line_errors=[{
                "type": "missing",
                "loc": ("feature_name",),
                "msg": "Field required",
                "input": {},
            }],
        )
        with pytest.raises(PermanentError, match="validation failed"):
            self._call(agent, system_prompt="x", user_message="y",
                       output_schema=FeatureSummary, context="test")

    def test_unknown_error_raises_retryable(self):
        agent = MagicMock()
        agent.call.side_effect = Exception("something unexpected")
        with pytest.raises(RetryableError):
            self._call(agent, system_prompt="x", user_message="y",
                       output_schema=FeatureSummary, context="test")


class TestFetchLinearIssueErrors:
    """Test _fetch_linear_issue HTTP error categorization."""

    def test_404_raises_permanent(self):
        from src.pipelines.doc_generate import _fetch_linear_issue

        mock_response = MagicMock()
        mock_response.status_code = 404
        mock_response.text = "Not Found"

        with pytest.raises(PermanentError, match="not found"):
            with MagicMock() as mock_client:
                # Simulate httpx.HTTPStatusError
                import asyncio
                from unittest.mock import patch, AsyncMock

                async def _raise_404(*a, **kw):
                    raise httpx.HTTPStatusError("404", request=MagicMock(), response=mock_response)

                with patch("src.pipelines.doc_generate.LinearClient") as MockLinear:
                    instance = MockLinear.return_value
                    instance.get_issue = _raise_404
                    _fetch_linear_issue("nonexistent-id")

    def test_429_raises_retryable(self):
        from src.pipelines.doc_generate import _fetch_linear_issue

        mock_response = MagicMock()
        mock_response.status_code = 429
        mock_response.headers = {"Retry-After": "30"}

        async def _raise_429(*a, **kw):
            raise httpx.HTTPStatusError("429", request=MagicMock(), response=mock_response)

        with pytest.raises(RetryableError, match="rate limited"):
            from unittest.mock import patch
            with patch("src.pipelines.doc_generate.LinearClient") as MockLinear:
                MockLinear.return_value.get_issue = _raise_429
                _fetch_linear_issue("some-id")

    def test_timeout_raises_retryable(self):
        from src.pipelines.doc_generate import _fetch_linear_issue

        async def _raise_timeout(*a, **kw):
            raise httpx.TimeoutException("Connection timed out")

        with pytest.raises(RetryableError, match="timeout"):
            from unittest.mock import patch
            with patch("src.pipelines.doc_generate.LinearClient") as MockLinear:
                MockLinear.return_value.get_issue = _raise_timeout
                _fetch_linear_issue("some-id")


class TestPublisherErrorHandling:
    """Test publisher branch conflict and auth error handling."""

    def test_branch_name_format(self):
        from src.approval.publisher import DocPublisher
        name = DocPublisher._make_branch_name("abc12345-xyz", "doc-generate")
        assert name.startswith("docs/doc-generate/")
        assert "abc12345" in name

    def test_pr_body_format(self):
        from src.approval.publisher import DocPublisher
        body = DocPublisher._make_pr_body("job-123", "doc-generate", "guides/test.mdx")
        assert "job-123" in body
        assert "doc-generate" in body
        assert "guides/test.mdx" in body
        assert "RetailGrid Doc Agent" in body

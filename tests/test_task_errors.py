"""
TEST 5 – Error Handling
========================
Verifies that the client and API return proper errors for invalid inputs,
bad credentials, and non-existent resources.
"""

import pytest
from unittest.mock import patch, MagicMock

from src.moss_client import (
    MossClient,
    MossConfig,
    MossAuthError,
    MossNotFoundError,
    MossRateLimitError,
    MossAPIError,
    MossClientError,
)
from helpers import requires_live_api


class TestErrorHandlingMocked:
    """Unit tests verifying error-code-to-exception mapping."""

    @pytest.mark.parametrize(
        "status_code,exception_class",
        [
            (401, MossAuthError),
            (403, MossAuthError),
            (404, MossNotFoundError),
            (429, MossRateLimitError),
            (422, MossAPIError),
            (500, MossAPIError),
        ],
    )
    def test_http_error_mapping(self, mock_config, status_code, exception_class):
        """Each HTTP error code maps to the correct exception type."""
        fake_resp = MagicMock()
        fake_resp.status_code = status_code
        fake_resp.json.return_value = {"error": {"message": "test error"}}
        fake_resp.headers = {"content-type": "application/json"}
        fake_resp.content = b""

        with patch("httpx.Client") as MockHTTP:
            instance = MockHTTP.return_value
            instance.request.return_value = fake_resp
            client = MossClient(config=mock_config)
            with pytest.raises(exception_class):
                client.retrieve_task("any-task-id")

    def test_missing_credentials_validation(self):
        """Config.validate() reports missing project_id and api_key."""
        config = MossConfig()
        errors = config.validate()
        assert len(errors) == 2
        assert any("MOSS_PROJECT_ID" in e for e in errors)
        assert any("MOSS_PROJECT_KEY" in e for e in errors)

    def test_partial_credentials_validation(self):
        """Config.validate() reports only the missing field."""
        config = MossConfig(project_id="proj123")
        errors = config.validate()
        assert len(errors) == 1
        assert "MOSS_PROJECT_KEY" in errors[0]

    def test_timeout_raises_client_error(self, mock_config):
        """An HTTP timeout raises MossClientError."""
        import httpx

        with patch("httpx.Client") as MockHTTP:
            instance = MockHTTP.return_value
            instance.request.side_effect = httpx.TimeoutException("timed out")
            client = MossClient(config=mock_config)
            with pytest.raises(MossClientError, match="timed out"):
                client.retrieve_task("task_timeout")


class TestErrorHandlingLive:
    """Live API error tests – skipped without credentials."""

    @requires_live_api
    def test_nonexistent_task_returns_404(self, live_client):
        """Retrieving a non-existent task ID should raise MossNotFoundError."""
        with pytest.raises((MossNotFoundError, MossAPIError)):
            live_client.retrieve_task("nonexistent-00000000-0000-0000-0000")

    @requires_live_api
    def test_invalid_auth_rejected(self):
        """An invalid API key should raise MossAuthError."""
        config = MossConfig(
            project_id="test-project",
            api_key="invalid_key_000000000000",
            base_url="https://inference.moss.dev/v1",
        )
        client = MossClient(config=config)
        with pytest.raises((MossAuthError, MossAPIError, MossClientError)):
            client.retrieve_task("any-task-id")
        client.close()
